"""Local measurement ledger. Sensor states continue to mean the latest reading."""

import asyncio
import json
import logging
import re
import time
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import voluptuous as vol
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from .bridge import persist
from .const import DOMAIN
from .model import Invalid, require
from .records import GUEST, METRICS, projected, valid_values

_LOGGER = logging.getLogger(__name__)

PHASES = {
    "idle",
    "connecting",
    "security",
    "subscribe",
    "identify",
    "count",
    "read",
    "settings",
    "sync",
    "complete",
    "failed",
}
PROBLEMS = {
    "none",
    "incomplete",
    "busy",
    "full",
    "security",
    "protocol",
    "link",
    "timeout",
}


def decode_diagnostics(payload):
    """Only forward known enums and counters. No raw proxy response or IDs."""
    data = json.loads(payload)
    require(isinstance(data, dict))
    result = {}
    for key, choices in (
        ("phase", PHASES),
        ("error_phase", PHASES),
        ("error", PROBLEMS),
        ("storage", {"ram", "flash", "error", "off"}),
    ):
        require(data.get(key) in choices)
        result[key] = data[key]
    for key in (
        "ok",
        "failed",
        "retries",
        "seen",
        "success",
        "failure",
        "ms",
        "groups",
        "expected",
        "queued",
        "capacity",
        "restored",
    ):
        require(type(data.get(key)) is int and 0 <= data[key] < 2**32)
        result[key] = data[key]
    require(type(data.get("rssi")) is int and -127 <= data["rssi"] <= 0)
    require(max(data["queued"], data["restored"]) <= data["capacity"] <= 256)
    require(max(data["groups"], data["expected"]) <= 256)
    return {**result, "rssi": data["rssi"] or None}


def bindings(path):
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    require(isinstance(data, dict) and len(data) <= 8)
    for entity, profile in data.items():
        require(re.fullmatch(r"sensor\.[a-z0-9_]+", entity))
        require(isinstance(profile, str) and re.fullmatch(r"[a-f0-9]{32}", profile))
    require(len(set(data.values())) == len(data))
    return data


def identities(link):
    base = link["base"]
    pairs = list(zip(base["profiles"], base["users"], strict=True))
    pairs.extend(link["archive"].values())
    users = {0: GUEST}
    for profile, user in pairs:
        require(users.setdefault(user["id"], profile["id"]) == profile["id"], "roster")
    return users


def merge(data, page, users):
    """Validate a whole page before committing. Never key by weight or receipt time."""
    require(isinstance(page, list) and len(page) <= 6)
    updated = data
    for row in page:
        require(isinstance(row, list) and len(row) == len(METRICS) + 2)
        uid, at, *values = row
        require(type(uid) is int and uid in users, "roster")
        require(type(at) is int and 946684800 <= at < 2**32)
        valid_values(values)
        if uid == 0:
            values[1:] = [None] * (len(values) - 1)
        member, key = users[uid], str(at)
        old = updated.get(member, {}).get("rows", {}).get(key)
        # A later page may complete a previously missing metric.
        if old is not None:
            values = [
                a if a is not None else b for a, b in zip(old, values, strict=True)
            ]
            if old == values:
                continue
        if updated is data:
            updated = deepcopy(data)
        updated.setdefault(member, {"rows": {}, "excluded": []})["rows"][key] = values
    return updated


class History:
    def __init__(self, hass, bridge):
        self.bridge = bridge
        self.store = Store(
            hass, 1, DOMAIN + ".history", private=True, atomic_writes=True
        )
        self.lock = asyncio.Lock()
        self.checked = -1e9
        self.online = False
        self.closed = False
        self.problem = "waiting"
        self.last_ack = 0
        self.last_saved = 0
        self.last_added = 0
        # Volatile receipts for the setup check. Never derive them from restored rows.
        self.receipts = {}
        self.revision = uuid4().hex
        self.listeners = set()
        self.sensors = {}
        self.routes = None

    def notify(self):
        self.revision = uuid4().hex
        for listener in tuple(self.listeners):
            listener()

    async def sync_members(self):
        """Only send confirmed device IDs. This does not start a BLE operation."""
        link = self.bridge.data
        if link.get("local_only") and "first_sample" in link:
            await self.save(merge(self.data, [link["first_sample"]], identities(link)))
            await self.bridge.commit(
                {k: v for k, v in link.items() if k != "first_sample"}
            )
            self.last_saved, self.last_added = int(time.time()), 1
        base = self.bridge.data["base"]
        wire = "".join(
            f"{u['id']:08x}{int(len(p['screens']) > 1)}"
            for p, u in zip(base["profiles"], base["users"], strict=True)
        )
        try:
            await self.bridge.check_version()
            if not wire and self.bridge.data.get("local_only"):
                self.routes = True
                return
            reply = await self.bridge.call("history_members", payload=wire)
            self.routes = (
                None
                if reply is None or base != self.bridge.data["base"]
                else reply == "ok"
            )
        except Invalid:
            self.routes = None

    async def diagnostics(self):
        state, report = "offline", None
        try:
            payload = await self.bridge.call("diagnostics")
            if payload is None:
                state = "legacy"
            else:
                state = "invalid"
                report = decode_diagnostics(payload)
                state = "online"
        except (ValueError, TypeError, OSError, HomeAssistantError):
            pass
        return {
            "state": state,
            "transfer": report,
            "problem": "receiving" if self.lock.locked() else self.problem,
            "last_ack": self.last_ack,
            "last_saved": self.last_saved,
            "last_added": self.last_added,
            "routes": self.routes,
        }

    async def load(self, hass):
        path = Path(hass.config.path(DOMAIN + "_history.json"))
        try:
            self.entities = await hass.async_add_executor_job(bindings, path)
        except (ValueError, OSError):
            self.entities = {}
            _LOGGER.error("Cannot load history sensor mapping. Check %s", path.name)
        self.legacy = (
            {} if self.bridge.data.get("native_sensors") else dict(self.entities)
        )
        if self.bridge.data.get("native_sensors"):
            self.entities = {}
        self.zone = await hass.async_add_executor_job(ZoneInfo, hass.config.time_zone)
        self.data = await self.store.async_load() or {}

    async def save(self, data):
        if data is not self.data:
            await persist(self.store, data)
            self.data = data
            self.notify()

    async def pull(self):
        """A lost receipt repeats the same page. Only verified writes release it."""
        if self.bridge.compatibility in ("unknown", "offline"):
            await self.bridge.check_version()
        if self.bridge.compatibility == "incompatible":
            self.problem = "incompatible"
            return False
        added = 0
        for _ in range(8):
            self.problem = "proxy"
            payload = await self.bridge.call("history")
            if payload is None:
                self.problem = "disabled"
                return False
            self.problem = "invalid"
            page = json.loads(payload)
            if page == []:
                self.problem = "none"
                return True
            try:
                users = identities(self.bridge.data)
                updated = merge(self.data, page, users)
            except Invalid as err:
                if str(err) == "roster":
                    self.problem = "roster"
                raise
            if updated is not self.data:
                added += sum(len(v["rows"]) for v in updated.values()) - sum(
                    len(v["rows"]) for v in self.data.values()
                )
                self.problem = "storage"
                fresh = [
                    (users[row[0]], row[1])
                    for row in page
                    if str(row[1])
                    not in self.data.get(users[row[0]], {}).get("rows", {})
                ]
                await self.save(updated)
                self.last_saved = int(time.time())
                for profile, at in fresh:
                    if (
                        self.receipts.get(profile, (0, 0))[0]
                        < at
                        <= self.last_saved + 15
                    ):
                        self.receipts[profile] = (at, time.monotonic())
                self.last_added = added
            self.problem = "ack"
            require(
                await self.bridge.call("history_ack", payload=payload) == "ok", "proxy"
            )
            self.last_ack = int(time.time())
            self.problem = "none"
            if len(page) < 6:
                return True
        return True

    async def refresh(self):
        async with self.lock:
            if self.closed or time.monotonic() - self.checked < 2:
                return
            self.checked = time.monotonic()
            try:
                self.online = await self.pull()
            except (ValueError, OSError, HomeAssistantError, TypeError):
                # Retain saved history and the unacknowledged page during outages.
                self.online = False

    async def mark(self, profile, at, exclude):
        require(946684800 <= at <= time.time() + 60)
        async with self.lock:
            require(not self.closed)
            # Keep flags independent so they also work for Recorder-only history.
            require(str(at) not in self.data.get(profile, {}).get("moves", {}), "moved")
            previous = self.data.get(profile, {}).get("excluded", [])
            if (at in previous) == exclude:
                return
            changed = deepcopy(self.data)
            member = changed.setdefault(profile, {"rows": {}, "excluded": []})
            member["excluded"] = sorted(set(previous) ^ {at})
            await self.save(changed)

    def view(self, profile, admin):
        now = int(time.time())
        member = self.data.get(profile, {})
        readings, excluded = projected(self.data, profile)
        rows = []
        for key, values in readings.items():
            at = int(key)
            if now - 32 * 86400 <= at <= now + 60:
                wall = datetime.fromtimestamp(at, self.zone).strftime(
                    "%Y-%m-%d %H:%M:%S"
                )
                rows.append([at, values[0], wall])
        return {
            "rows": sorted(rows),
            "excluded": sorted(excluded),
            "moved": [int(k) for k in member.get("moves", {})],
            "editable": admin,
            "online": self.online,
        }


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/history",
        vol.Required("entity_id"): str,
        vol.Optional("at"): vol.All(int, vol.Range(min=946684800, max=2**32 - 1)),
        vol.Optional("exclude"): bool,
    }
)
@websocket_api.async_response
async def ws_history(hass, connection, msg):
    runtime = hass.data.get(DOMAIN)
    history = runtime and runtime.get("history")
    entity = msg["entity_id"]
    user = connection.user
    edit = "exclude" in msg or "at" in msg
    if (
        not user
        or not user.permissions.check_entity(entity, POLICY_READ)
        or (edit and not user.is_admin)
    ):
        connection.send_error(msg["id"], "unauthorized", "Access denied")
        return
    if not history or entity not in history.entities:
        connection.send_result(msg["id"], None)
        return
    profile = history.entities[entity]
    try:
        if edit:
            require(type(msg.get("at")) is int and type(msg.get("exclude")) is bool)
            await history.mark(profile, msg["at"], msg["exclude"])
        elif not history.lock.locked():
            await history.refresh()
        connection.send_result(msg["id"], history.view(profile, user.is_admin))
    except (Invalid, OSError, HomeAssistantError):
        connection.send_error(msg["id"], "history", "Could not update history")
