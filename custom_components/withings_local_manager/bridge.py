"""Private, explicitly paired ESPHome transport and single-use write previews."""

import json
import re
import time
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .model import Invalid, require, validate_profiles
from .roster import build, encode, summary


async def persist(store, data):
    await store.async_save(data)
    if await store.async_load() != data:
        raise HomeAssistantError("Store write not verified")


def seed(path):
    if not path.is_file():
        return None
    content = json.loads(path.read_text(encoding="utf-8-sig"))
    require(re.fullmatch(r"[a-z0-9-]+", content["node"]))
    require(re.fullmatch(r"[a-f0-9]{64}", content["access"]))
    base = content["base"]
    encode(base, True)
    require(
        all(
            p["initials"] == u["sn"]
            for p, u in zip(base["profiles"], base["users"], strict=True)
        )
    )
    return {
        "node": content["node"],
        "access": content["access"],
        "base": base,
        "pending": None,
        "archive": {},
        "last": "seed",
        "previous": None,
    }


async def initialize(hass, store, state):
    link_store = Store(hass, 1, DOMAIN + ".bridge", private=True, atomic_writes=True)
    data = await link_store.async_load()
    if data is None:
        path = Path(hass.config.path(DOMAIN + "_bootstrap.json"))
        data = await hass.async_add_executor_job(seed, path)
        if data is None:
            return None
        # A first import may populate an empty panel but must never overwrite edits.
        if not state["profiles"] and not state["backups"]:
            state["profiles"] = validate_profiles(data["base"]["profiles"])
            state["revision"] = uuid4().hex
            await persist(store, state)
        await persist(link_store, data)
    return Bridge(hass, link_store, data)


class Bridge:
    def __init__(self, hass, store, data):
        self.hass = hass
        self.store = store
        self.data = data
        self.preview = None

    async def commit(self, data):
        await persist(self.store, data)
        self.data = data

    async def call(self, op, ticket="", payload=""):
        # Use the already connected, encrypted ESPHome client. Never put personal
        # settings or the display PIN in service events, entity states or traces.
        try:
            peers = []
            for entry in self.hass.config_entries.async_loaded_entries("esphome"):
                node = entry.runtime_data
                if (
                    not node.available
                    or getattr(node.device_info, "name", None) != self.data["node"]
                ):
                    continue
                if not entry.data.get("noise_psk"):
                    continue
                peers.extend(
                    (node.client, s)
                    for s in node.services.values()
                    if s.name == "wlm_control"
                )
            require(len(peers) == 1, "proxy")
            client, service = peers[0]
            args = {
                "access_code": self.data["access"],
                "operation": op,
                "ticket": ticket,
                "payload_hex": payload,
            }
            response = await client.execute_service(
                service, args, return_response=True, timeout=5
            )
            require(response.success, "proxy")
            value = json.loads(response.response_data)["result"]
            if op == "queue" and value == "rejected":
                return [ticket, "rejected", "idle"]
            result = value.split("|")
            require(len(result) == 3, "proxy")
            return result
        except Exception:  # noqa: BLE001 - shield transport failures containing private request data
            raise Invalid("proxy") from None

    async def reconcile(self, result):
        ticket, status, _ = result
        pending = self.data["pending"]
        if not pending:
            return self.data["last"]
        if pending["ticket"] != ticket:
            return "uncertain"
        if status in ("queued", "sending"):
            return status
        if status not in ("ack", "cancelled", "expired", "mismatch", "rejected"):
            return "uncertain"
        link = deepcopy(self.data)
        if status == "ack":
            old = link["base"]
            link["previous"] = old
            link["base"] = pending["base"]
            link["archive"].update(
                {
                    p["id"]: [p, u]
                    for p, u in zip(old["profiles"], old["users"], strict=True)
                }
            )
        link.update(pending=None, last=status)
        await self.commit(link)
        return status

    async def handle(self, state, message):
        action = message["action"]
        pending = self.data["pending"]
        profiles = state["profiles"]
        if action != "status":
            require(message.get("revision") == state["revision"], "stale")
        if action == "pin":
            pin = message.get("pin", "")
            require(re.fullmatch("[0-9]{6}", pin), "pin")
            result = await self.call("pin", payload=pin)
        elif action == "pair":
            require(not pending, "pending")
            result = await self.call("pair")
        elif action == "cancel":
            require(pending and pending["ticket"] == message.get("target"), "stale")
            result = await self.call("cancel", pending["ticket"])
        elif action == "send":
            preview, self.preview = self.preview, None
            require(
                not pending
                and preview
                and preview["id"] == message.get("target")
                and preview["revision"] == state["revision"]
                and preview["until"] > time.monotonic(),
                "stale",
            )
            require(message.get("confirmed") is True, "invalid")
            ticket = preview["id"]
            # A crash or transport timeout leaves a recoverable record. Never retry
            # automatically, including after a proxy reboot with no matching ticket.
            link = deepcopy(self.data)
            link["pending"] = {"ticket": ticket, "base": preview["base"]}
            await self.commit(link)
            result = await self.call("queue", ticket, preview["wire"])
        else:
            result = await self.call("status")
        status = await self.reconcile(result)
        base = self.data["base"]
        changes = summary(base, profiles)
        view = {
            "node": self.data["node"],
            "pair": result[2],
            "status": status,
            "ticket": (self.data["pending"] or {}).get("ticket", ""),
            "changes": changes,
            "changed": profiles != base["profiles"],
        }
        if action == "preview":
            require(
                not self.data["pending"] and result[2] not in ("pin", "pairing"),
                "pending",
            )
            mode, plan = build(
                base,
                profiles,
                self.hass.config.time_zone,
                int(time.time()),
                self.data["archive"],
            )
            require(mode != "same", "same")
            token = uuid4().hex
            self.preview = {
                "revision": state["revision"],
                "base": plan,
                "id": token,
                "wire": encode(plan, mode == "profiles"),
                "until": time.monotonic() + 120,
            }
            view.update(mode=mode, token=token)
        return view
