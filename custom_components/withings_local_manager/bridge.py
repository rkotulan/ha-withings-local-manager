"""Private, explicitly paired ESPHome transport and single-use write previews."""

import json
import re
import time
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from .const import DOMAIN, SCALE_MODELS
from .model import Invalid, require, validate_profiles
from .roster import build, encode, summary

STATUS_QUERIES = ("status_v2", "status_v3", "status_v4")
ADDRESS = re.compile(r"(?:[a-f0-9]{2}:){5}[a-f0-9]{2}", re.IGNORECASE)


def decode_info(value):
    """Only protocol 1 is supported. Firmware patch versions may differ."""
    parts = value.split("|")
    require(len(parts) in (7, 8), "incompatible")
    # A provisioning-capable node appends an eighth "provision" capability
    # field. It is separate from the member ids slot because such a node has
    # real members, unlike learning and managed nodes whose token stands alone.
    provision = len(parts) == 8
    require(not provision or parts[7] == "provision", "incompatible")
    protocol, version, model, history, address, identity, ids = parts[:7]
    require(
        protocol == "1" and model in SCALE_MODELS and history in ("0", "1"), "incompatible"
    )
    require(
        re.fullmatch(r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}", version), "incompatible"
    )
    require(
        ADDRESS.fullmatch(address) and (not identity or ADDRESS.fullmatch(identity)),
        "incompatible",
    )
    users = [] if ids in ("learn", "managed") and history == "1" else ids.split(",")
    require(
        len(users) <= 8
        and all(
            re.fullmatch("[1-9][0-9]{0,9}", i) and int(i) < 0xFFFFFFFF for i in users
        ),
        "incompatible",
    )
    require(len(set(users)) == len(users), "incompatible")
    return {
        "version": version,
        "model": model,
        "managed": ids == "managed",
        "provision": provision,
        "address": address.upper(),
        "identity": identity.upper(),
        "users": sorted(map(int, users)),
        "history": history == "1",
    }


ACTIVE = (
    "queued",
    "retry",
    "sending",
    "profiles_queued",
    "profiles_received",
    "screens_retry",
)


async def persist(store, data):
    await store.async_save(data)
    if await store.async_load() != data:
        raise HomeAssistantError("Store write not verified")


def seed(path):
    if not path.is_file():
        return None
    content = json.loads(path.read_text(encoding="utf-8-sig"))
    return link_data(content)


def link_data(content):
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
    def __init__(self, hass, store, data, *, primary=None):
        self.primary = primary
        self.hass = hass
        self.store = store
        self.data = data
        self.preview = None
        self.changed = None
        self.unlisted_users = None
        self.adoption = None
        self.info = None
        self.compatibility = "unknown"

    async def commit(self, data):
        await persist(self.store, data)
        previous = self.data["base"]
        self.data = data
        if self.changed and previous != data["base"]:
            self.changed()

    def encrypted_peer(self):
        """Use only the linked ESPHome node with a single encrypted service."""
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
                (node.client, s, entry.data["noise_psk"])
                for s in node.services.values()
                if s.name == "wlm_control"
            )
        require(len(peers) == 1, "proxy")
        return peers[0]

    async def call(self, op, ticket="", payload=""):
        # Use the already connected, encrypted ESPHome client. Never put personal
        # settings or the display PIN in service events, entity states or traces.
        try:
            require(not getattr(self, "detached", False), "offline")
            client, service, _ = self.encrypted_peer()
            operation = op
            if self.data.get("secondary"):
                require(self.primary and self.primary.data["node"] == self.data["node"], "proxy")
                operation = f"2/{self.data['scale_address']}/{self.data['scale_identity']}/{op}"
            args = {
                "access_code": (self.primary or self).data["access"],
                "operation": operation,
                "ticket": ticket,
                "payload_hex": payload,
            }
            response = await client.execute_service(
                service, args, return_response=True, timeout=5
            )
            require(response.success, "proxy")
            value = json.loads(response.response_data)["result"]
            require(value != "denied", "proxy")
            if op in (
                "history",
                "history_ack",
                "discover_users",
                "discover_ack",
                "diagnostics",
                "scale_status",
                "key_status",
                "key_save",
                "history_members",
                "bind_target",
                "nearby",
                "slots",
                "rights",
                "manage",
                "unlink",
                "info",
                "learn_start",
                "learn_read",
                "learn_stop",
            ):
                require(isinstance(value, str) and len(value) <= 2048, "proxy")
                return None if value == "rejected" else value
            if op in STATUS_QUERIES and value == "rejected":
                # Older firmware (including the read-only trial) only knows status.
                return None
            if op in ("queue", "screens", "profiles") and value == "rejected":
                return [ticket, "rejected", "idle"]
            if op.startswith("inspect_") and value == "rejected":
                raise Invalid("proxy")
            if value in ("busy", "no_pin", "rejected"):
                raise Invalid("pin" if value == "no_pin" else "pending")
            result = value.split("|")
            require(len(result) == (5 if op in STATUS_QUERIES else 3), "proxy")
            return result
        except Invalid:
            raise
        except Exception:  # noqa: BLE001 - shield transport failures containing private request data
            raise Invalid("proxy") from None

    async def check_version(self):
        try:
            payload = await self.call("info")
        except Invalid:
            self.compatibility = "offline"
            raise
        self.compatibility = "incompatible"
        self.info = None
        pinned = self.data.get("scale_address")
        if payload is None:
            require(not pinned and not self.data.get("local_only"), "incompatible")
            self.compatibility = "legacy"
            return
        parts = payload.split("|")
        waiting = len(parts) == 7 and parts[4:6] == ["pending", ""]
        if waiting:
            # Validate the node's mode and compiled roster before disclosing a target.
            from .wizard import validate_address

            require(pinned and "scale_identity" in self.data, "wrong_scale")
            validate_address(pinned, self.data["scale_identity"])
            parts[4:6] = [pinned, self.data["scale_identity"]]
            payload = "|".join(parts)
        info = decode_info(payload)
        learning = not info["users"] and not info["managed"]
        if info["managed"]:
            require(not self.primary and not self.data.get("local_only"), "incompatible")
            require(pinned and "scale_identity" in self.data, "wrong_scale")
            require(self.data["base"]["users"], "roster")
        # A second target always uses dynamic IDs, even with a full roster.
        promoted = learning and not self.primary and not self.data.get("local_only")
        if promoted:
            require(self.data.get("managed_roster") and pinned and info["identity"]
                    and self.data["base"]["users"], "incompatible")
        else:
            require(learning == bool(self.primary or self.data.get("local_only")), "incompatible")
        # A later profile edit can move a compiled ID to the archive. A foreign
        # ID must never receive this household's routing table.
        known = {u["id"] for u in self.data["base"]["users"]}
        known.update(u["id"] for _, u in self.data["archive"].values())
        require(set(info["users"]) <= known, "roster")
        require(not pinned or info["address"] == pinned, "wrong_scale")
        require(
            "scale_identity" not in self.data
            or self.data["scale_identity"] == info["identity"],
            "wrong_scale",
        )
        if waiting:
            require(info["history"], "incompatible")
            require(
                await self.call("bind_target", pinned, info["identity"]) == "ok",
                "wrong_scale",
            )
            # Do not release a queue or send settings until the actual target matches.
            require(await self.call("info") == payload, "wrong_scale")
        if self.primary and not self.data.get("local_only"):
            require(self.data.get("managed_roster") and self.data["base"]["users"], "roster")
            require(await self.call("manage") == "ok", "disabled")
        if promoted:
            require(await self.call("rights") == "profiles", "disabled")
        self.info = info
        self.compatibility = "compatible"

    async def permissions(self):
        await self.check_version()
        response = await self.call("status_v4")
        if (response and response[4] == "none" and self.data.get("managed_roster")
                and not self.primary and self.info and not self.info["managed"] and not self.info["users"]):
            # The ESP forgets write activation on reboot. Restore only after
            # routing has been established for the confirmed roster.
            if await self.call("manage") == "ok":
                response = await self.call("status_v4")
        require(not self.info or response is not None, "incompatible")
        self.profile_queue = response is not None
        if response is None:
            response = await self.call("status_v3")
        durable = response is not None
        if not durable:
            response = await self.call("status_v2")
        if response is None:
            return await self.call("status"), False, "none", False
        require(
            response[3] in ("0", "1")
            and response[4] in ("none", "screens", "profiles"),
            "proxy",
        )
        if self.data.get("local_only"):
            # Even after a cancelled first transfer this is still a reader.
            if response[4] != "none":
                require(response[4] == "profiles" and await self.call("rights") == "profiles", "incompatible")
            return response[:3], response[3] == "1", "none", durable
        return response[:3], response[3] == "1", response[4], durable

    async def can_take_over(self):
        return bool(self.profile_queue and self.info and self.info["identity"]
                    and self.data.get("scale_identity") and not self.data.get("archive")
                    and await self.call("rights") == "profiles")

    @property
    def scale_backup(self):
        """Project the protected pre-write copy into the local backup list."""
        profiles = self.data.get("profile_backup")
        if not profiles or self.data["pending"]:
            return None
        # Older backups have no creation time. Don't infer one from a weigh-in.
        created = self.data.get("profile_backup_at")
        return {
            "id": "scale-" + (created or "legacy"),
            "created": created,
            "kind": "scale",
            "profiles": profiles,
        }

    @property
    def queued_screens(self):
        return (self.data["pending"] or {}).get("durable") is True

    @property
    def monitoring(self):
        return self.queued_screens or (self.data["pending"] or {}).get("roster") is True

    def can_review_interrupted(self, result):
        """Only the same approved roster can recover an ambiguous write."""
        pending = self.data["pending"]
        if not self.profile_queue or not pending or not pending.get("roster"):
            return False
        ticket, status, _ = result
        if not ticket and status == "idle":
            return True
        return ticket == pending["ticket"] and (
            status == "uncertain"
            or (
                pending.get("recovery")
                and status in ("cancelled", "mismatch", "rejected")
            )
        )

    async def restore(self, result, writes, durable):
        """Recover an interrupted handoff or proxy reboot using the approved snapshot."""
        pending = self.data["pending"]
        ticket, status, pair = result
        if not self.queued_screens or ticket == pending["ticket"]:
            return result
        if not durable or writes == "none" or pair in ("pin", "pairing", "verifying"):
            return result
        if not ((not ticket and status == "idle") or ticket == pending["prior"]):
            return result
        if status == "sending":
            return result
        # A stale status cannot overwrite a newer job. The proxy compares the
        # expected ticket before accepting a complete, validated screen list.
        wire = encode(pending["base"], False)
        reply = await self.call("screens", pending["ticket"], ticket + "|" + wire)
        if reply[1] == "rejected":
            # The previous job may have started while HA saved the new one.
            # Keep the new snapshot until the old one leaves the sending state.
            current, _, _, _ = await self.permissions()
            if current[0] != ticket or current[1] == "sending":
                return current
        return reply

    async def refresh(self):
        """Run independently of the panel. Never re-arm legacy or profile jobs."""
        if self.monitoring:
            result, _, writes, durable = await self.permissions()
            await self.reconcile(await self.restore(result, writes, durable))

    async def reconcile(self, result):
        ticket, status, _ = result
        pending = self.data["pending"]
        if not pending:
            return self.data["last"]
        if (
            pending.get("roster")
            and pending.get("received")
            and not ticket
            and status == "idle"
        ):
            # A reboot discarded the RAM queue. HA already observed the first
            # ACK, so the only outstanding group is the screen list.
            ticket, status = pending["ticket"], "partial"
        if pending["ticket"] != ticket:
            if (
                self.queued_screens
                and ticket == pending["prior"]
                and status == "sending"
            ):
                return "handoff"
            return "uncertain"
        if status in ACTIVE:
            if (
                pending.get("roster")
                and not pending.get("received")
                and status in ("profiles_received", "screens_retry")
            ):
                link = deepcopy(self.data)
                link["pending"]["received"] = True
                await self.commit(link)
            return status
        if pending.get("recovery") and status not in ("ack", "partial"):
            # Cancelling a retry does not resolve the original delivery.
            return "uncertain"
        if status == "uncertain" and self.queued_screens:
            # An unexpected protocol reply differs from a silent disconnect.
            # Do not let a later proxy reboot turn it back into a retry.
            link = deepcopy(self.data)
            link["pending"]["durable"] = False
            await self.commit(link)
            return "uncertain"
        if status == "partial" and not pending.get("roster"):
            return "uncertain"
        if status not in (
            "ack",
            "partial",
            "cancelled",
            "stopped",
            "expired",
            "mismatch",
            "rejected",
            "refused",
        ):
            return "uncertain"
        link = deepcopy(self.data)
        if status in ("ack", "partial"):
            # Only command 269 was acknowledged in a partial transfer. Keep
            # those stable IDs, but require a new review for command 1292.
            link["screens_unconfirmed"] = status == "partial"
            old = link["base"]
            link["previous"] = old
            link["base"] = pending["base"]
            if pending.get("initial"):
                # The old mapping has no real user records or screen order.
                link.update(local_only=False, managed_roster=True, previous=None)
                link.pop("learned_ids", None)
                link["awaiting_first_backup"] = True
            else:
                link["archive"].update(
                    {
                        p["id"]: [p, u]
                        for p, u in zip(old["profiles"], old["users"], strict=True)
                    }
                )
            if status == "ack" and link.pop("awaiting_first_backup", False):
                link["first_roster"] = deepcopy(link["base"])
        link.update(pending=None, last=status)
        await self.commit(link)
        return status

    async def profile_status(self, state):
        """Describe only the current draft. An old ACK cannot confirm new edits."""
        if self.data.get("local_only"):
            if self.data["pending"]:
                view = await self.handle(state, {"action": "status"})
                if self.data.get("local_only"):
                    return {"status": view["status"], "pending": bool(self.data["pending"]),
                            "takeover": True, "writes": "none"}
            else:
                await self.check_version()
                available = bool(self.info and self.info["identity"] and
                                 await self.call("rights") == "profiles")
                return {"status": "local", "takeover": available, "writes": "none"}
        view = await self.handle(state, {"action": "status"})
        pending = self.data["pending"]
        base = self.data["base"]["profiles"]
        target = pending["base"]["profiles"] if pending else base
        profiles = state["profiles"]
        status = view["status"]
        if not pending and not view["screens_unconfirmed"]:
            if profiles != base and status in ("seed", "ack", "cancelled"):
                status = "draft"
            elif profiles == base and status == "cancelled":
                status = "unchanged"
        # A local delete/import/restore must never hitch a ride on a later save.
        # A single older draft can be submitted by opening that exact profile.
        eligible = []
        writes = view["writes"]
        ready = (
            self.profile_queue
            and not (self.unlisted_users and self.unlisted_users())
            and writes != "none"
            and not self.data.get("screens_unconfirmed")
            and view["pair"] not in ("pin", "pairing", "verifying")
            and (not pending or status in ("profiles_queued", "queued", "retry"))
            and not (pending or {}).get("recovery")
        )
        if ready and profiles == target:
            eligible = [p["id"] for p in profiles]
            if writes == "profiles":
                eligible.append("add")
        elif ready and not state.get("review_required"):
            for i, p in enumerate(profiles):
                if (
                    i < len(target)
                    and p["id"] == target[i]["id"]
                    and profiles[:i] + [target[i]] + profiles[i + 1 :] == target
                ) or (
                    writes == "profiles"
                    and i == len(target)
                    and profiles[:-1] == target
                ):
                    eligible.append(p["id"])

        def member_status(profile):
            if profile not in target:
                if not pending and status in (
                    "expired",
                    "rejected",
                    "mismatch",
                    "refused",
                ):
                    return status
                return "draft"
            if profile not in base or self.data.get("screens_unconfirmed"):
                return status
            if self.data["last"] in ("ack", "seed"):
                return self.data["last"]
            return "unchanged"

        return {
            "status": status,
            "writes": writes,
            "eligible": eligible,
            "pending": bool(pending),
            "draft": profiles != target,
            "members": {p["id"]: member_status(p) for p in profiles},
        }

    async def prepare_save(self, current, new, msg):
        """Validate before storing an edit or touching a waiting job."""
        info = await self.profile_status(current)
        key = "add" if msg["action"] == "add" else msg["target"]
        require(key in info.get("eligible", []), "pending")
        pending = self.data["pending"]
        target = (pending or self.data)["base"]["profiles"]
        if new["profiles"] == target:
            return False
        mode, plan = build(
            self.data["base"],
            new["profiles"],
            self.hass.config.time_zone,
            int(time.time()),
            self.data["archive"],
        )
        require(not summary(self.data["base"], new["profiles"])["removed"], "removal")
        require(info["writes"] in ("profiles", mode) or mode == "same", "disabled")
        encode(plan, mode == "profiles")
        return True

    async def queue_save(self, state):
        """Use the same revision, permissions and device checks as manual sends."""
        self.preview = None
        pending = self.data["pending"]
        revision = state["revision"]
        replace_screens = (
            self.queued_screens
            and all(
                {**p, "screens": []} == {**b, "screens": []}
                for p, b in zip(state["profiles"], self.data["base"]["profiles"])
            )
            and len(state["profiles"]) == len(self.data["base"]["profiles"])
        )
        if pending and not replace_screens:
            # The proxy compares tickets and refuses to cancel a started job.
            # Do not replace it until cancellation of this exact job is certain.
            result = await self.handle(
                state,
                {"action": "cancel", "revision": revision, "target": pending["ticket"]},
            )
            require(result["status"] in ("cancelled", "stopped"), "pending")
        if not replace_screens and state["profiles"] == self.data["base"]["profiles"]:
            return
        preview = await self.handle(state, {"action": "preview", "revision": revision})
        require(
            not preview["recovery"] and not preview["changes"]["removed"], "pending"
        )
        await self.handle(
            state,
            {
                "action": "send",
                "revision": revision,
                "target": preview["token"],
                "confirmed": True,
            },
        )

    async def handle(self, state, message):
        action = message["action"]
        pending = self.data["pending"]
        profiles = state["profiles"]
        if action != "status":
            require(message.get("revision") == state["revision"], "stale")
        initial = bool(self.data.get("local_only"))
        if initial:
            require(action in ("status", "pair", "stop_pair", "pin", "provision", "preview", "send", "cancel"), "disabled")
            if action == "cancel":
                require(pending and pending.get("initial"), "disabled")
        if action == "pin":
            pin = message.get("pin", "")
            require(re.fullmatch("[0-9]{6}", pin), "pin")
        if action == "send":
            preview, self.preview = self.preview, None
            require(
                preview
                and preview["replaces"] == (pending or {}).get("ticket")
                and preview["id"] == message.get("target")
                and preview["revision"] == state["revision"]
                and preview["until"] > time.monotonic(),
                "stale",
            )
            require(message.get("confirmed") is True, "invalid")
            require(
                not preview["removes"] or message.get("confirm_removal") is True,
                "removal",
            )
            require(
                not preview["recovery"] or message.get("confirm_recovery") is True,
                "recovery",
            )
        result, can_pair, writes, durable = await self.permissions()
        if initial and action in ("preview", "send"):
            require(await self.can_take_over() and self.adoption, "disabled")
            require(set(state.get("prepared", [])) == {p["id"] for p in profiles}, "incomplete")
            require(await self.call("history") == "[]", "busy_proxy")
            writes = "profiles"
        elif initial and pending and pending.get("initial"):
            writes = "profiles"
        pairing = result[2] in ("pin", "pairing", "verifying")
        if action in ("pin", "pair", "stop_pair"):
            require(can_pair, "disabled")
            require(not pending, "pending")
            self.preview = None
            if action == "pin":
                require(result[2] == "pin", "pin")
                result = await self.call("pin", payload=pin)
            elif action == "stop_pair":
                require(result[2] in ("pin", "pairing"), "stale")
                result = await self.call("stop_pair")
            else:
                require(not pairing, "pending")
                result = await self.call("pair")
        elif action == "provision":
            # Own-key provisioning of a factory unit. The minted key must already
            # be stored on the node (delivered via key_save); the manager and
            # firmware both refuse an installed scale.
            require(self.info and self.info.get("provision"), "disabled")
            require(can_pair and not pending and not pairing, "pending")
            self.preview = None
            result = await self.call("provision")
        elif action == "cancel":
            require(pending and pending["ticket"] == message.get("target"), "stale")
            if self.queued_screens and result[:2] == ["", "idle"]:
                # Proxy lost its RAM queue. Do not restore it during cancellation.
                result = [pending["ticket"], "stopped", result[2]]
            else:
                result = await self.call("cancel", pending["ticket"])
        elif action == "send":
            require(not pairing and result[1] != "sending", "pending")
            detected = self.adoption(preview["base"]["profiles"]) if self.adoption else {}
            require(detected == preview["detected"], "stale")
            if detected:
                require(message.get("confirm_adoption") is True, "review")
            require(initial == preview["initial"], "stale")
            if initial:
                require(detected and type(message.get("member_count")) is int
                        and message["member_count"] == len(detected), "review")
            if preview["recovery"]:
                require(
                    self.can_review_interrupted(result)
                    and pending["base"] == preview["base"],
                    "stale",
                )
            elif pending:
                require(
                    self.queued_screens
                    and pending["ticket"] == result[0]
                    and result[1] in ("queued", "retry"),
                    "stale",
                )
            else:
                require(result[1] not in ACTIVE, "pending")
            require(writes in ("profiles", preview["mode"]), "disabled")
            if preview["mode"] == "profiles":
                require(
                    preview["v4"] == self.profile_queue
                    and preview["prior"] == result[0],
                    "stale",
                )
            require(
                preview["durable"] == (durable and preview["mode"] == "screens"),
                "stale",
            )
            ticket = preview["id"]
            # Commit before the first network write. A subsequent draft edit
            # must never change the contents of an already approved transfer.
            link = deepcopy(self.data)
            link["pending"] = {"ticket": ticket, "base": preview["base"]}
            if preview["durable"]:
                link["pending"].update(durable=True, prior=result[0])
            if preview["mode"] == "profiles":
                # Persist the last known list before any service call. The
                # panel can restore this as a draft without touching the scale.
                if initial:
                    link["pending"]["initial"] = True
                    require(await self.call("manage") == "ok", "disabled")
                else:
                    link["profile_backup"] = deepcopy(link["base"]["profiles"])
                    link["profile_backup_at"] = datetime.now(UTC).isoformat()
                if preview["v4"]:
                    link["pending"]["roster"] = True
                    if preview["recovery"]:
                        link["pending"]["recovery"] = True
            await self.commit(link)
            if preview["durable"]:
                result = await self.restore(result, writes, durable)
            elif link["pending"].get("roster"):
                result = await self.call(
                    "profiles", ticket, result[0] + "|" + preview["wire"]
                )
                if result[1] == "rejected" and preview["recovery"]:
                    link = deepcopy(self.data)
                    link["pending"] = pending
                    await self.commit(link)
                    raise Invalid("pending")
            else:
                result = await self.call("queue", ticket, preview["wire"])
        elif action in ("status", "preview"):
            result = await self.restore(result, writes, durable)
        status = await self.reconcile(result)
        base = self.data["base"]
        pending = self.data["pending"]
        recovery = bool(
            status == "uncertain"
            and writes == "profiles"
            and self.can_review_interrupted(result)
        )
        if recovery:
            # Review the saved snapshot even if someone edited the local draft.
            profiles = pending["base"]["profiles"]
        replace = durable and self.queued_screens and status in ("queued", "retry")
        comparison = pending["base"] if replace else base
        changes = summary(comparison, profiles)
        incomplete = self.data.get("screens_unconfirmed", False) and not pending
        screens_only = [
            {k: v for k, v in p.items() if k != "screens"} for p in profiles
        ] == [{k: v for k, v in p.items() if k != "screens"} for p in base["profiles"]]
        view = {
            "node": self.data["node"],
            "compatibility": self.compatibility,
            "firmware": (self.info or {}).get("version"),
            "pair": result[2],
            "can_pair": can_pair,
            "provision": bool(self.info and self.info.get("provision")),
            "writes": writes,
            "screens_only": screens_only,
            "durable": self.queued_screens if pending else durable and screens_only,
            "replace": replace and screens_only,
            "status": status,
            "ticket": (self.data["pending"] or {}).get("ticket", ""),
            "changes": changes,
            "changed": incomplete or profiles != comparison["profiles"] or bool(initial and action == "preview"),
            "screens_unconfirmed": incomplete,
            "recovery": recovery,
        }
        if not pending and action != "preview" and self.data.get("profile_backup"):
            view["profile_backup"] = self.data["profile_backup"]
        if action == "preview":
            require(
                not pairing
                and (
                    (not pending and result[1] not in ACTIVE)
                    or (replace and screens_only)
                    or recovery
                ),
                "pending",
            )
            detected = self.adoption(profiles) if self.adoption else {}
            if detected:
                require(writes == "profiles" and self.profile_queue, "disabled")
                view["adopting"] = [p["initials"] for p in profiles if p["id"] in detected]
                if initial:
                    view["initial"] = True
            if recovery:
                # Rebuilding would allocate new device IDs for added users.
                mode, plan = "profiles", pending["base"]
                assigned = {p["id"]: u["id"] for p, u in zip(
                    plan["profiles"], plan["users"], strict=True)}
                require(all(assigned.get(pid) == uid for pid, uid in detected.items()), "stale")
                view["review_profiles"] = profiles
            else:
                mode, plan = build(
                    {"profiles": [], "users": []} if initial else comparison,
                    profiles,
                    self.hass.config.time_zone,
                    int(time.time()),
                    self.data["archive"],
                    detected=detected,
                )
            if mode == "same" and incomplete:
                mode = "screens"
            require(mode != "same", "same")
            require(not pending or recovery or mode == "screens", "pending")
            require(writes in ("profiles", mode), "disabled")
            token = uuid4().hex
            self.preview = {
                "initial": initial,
                "detected": detected,
                "revision": state["revision"],
                "removes": bool(changes["removed"]),
                "recovery": recovery,
                "v4": self.profile_queue,
                "prior": result[0],
                "mode": mode,
                "replaces": (pending or {}).get("ticket"),
                "durable": durable and mode == "screens",
                "base": plan,
                "id": token,
                "wire": encode(plan, mode == "profiles"),
                "until": time.monotonic() + 120,
            }
            # Never expose numeric device IDs or the serialized payload.
            view.update(
                mode=mode, token=token, names=[u.get("fn", "") for u in plan["users"]]
            )
            if mode == "profiles":
                before = {p["id"]: p for p in comparison["profiles"]}
                view["profile_queue"] = self.profile_queue
                view["old_values"] = [
                    {
                        k: old[k]
                        for k in (
                            "name",
                            "initials",
                            "height_cm",
                            "weight_kg",
                            "birth_date",
                            "sex",
                        )
                        if old and old[k] != p[k]
                    }
                    for p in profiles
                    for old in [before.get(p["id"])]
                ]
        return view
