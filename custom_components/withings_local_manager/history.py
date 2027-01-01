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
from .detection import Detection, active_profiles
from .model import Invalid, require
from .records import (
    GUEST, METRICS, PULSE, attach_pulse, consume_pulse, projected, pulse_status,
    same_weight, valid_values,
)
from .scales import instances, suffix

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
    if "conflicts" in data:
        require(type(data["conflicts"]) is int and 0 <= data["conflicts"] < 2**32)
        result["conflicts"] = data["conflicts"]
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


def merge(data, page, users, conflicts=None):
    """Validate a whole page before committing. Never key by weight or receipt time."""
    require(isinstance(page, list) and len(page) <= 6)
    updated = data
    for row in page:
        require(isinstance(row, list) and len(row) == len(METRICS) + 2)
        uid, at, *values = row
        require(type(uid) is int and uid in users, "roster")
        require(type(at) is int and 946684800 <= at < 2**32)
        member, key = users[uid], str(at)
        source = updated.get(member, {})
        old = source.get("rows", {}).get(key)
        if values[0] is None:
            # Only a well-formed standalone heart rate is accepted without weight.
            bpm = values[PULSE]
            require(uid != 0 and type(bpm) in (float, int) and 0 < bpm < 1e17)
            require(all(v is None for i, v in enumerate(values) if i != PULSE))
            if (old and old[PULSE]) or key in source.get("pulses", {}):
                continue
            if updated is data:
                updated = deepcopy(data)
            attach_pulse(updated.setdefault(member, {"rows": {}, "excluded": []}), key, bpm)
            continue
        valid_values(values)
        if values[PULSE] == 0:
            values[PULSE] = None
        if uid == 0:
            values[1:] = [None] * (len(values) - 1)
        # A later page may complete a previously missing metric.
        if old is not None:
            if not same_weight(old[0], values[0]):
                if conflicts is not None:
                    conflicts.add((uid, at))
                continue  # Same identity, conflicting weight. Never combine these.
            values = [
                b if a is None or (i == PULSE and a == 0) else a
                for i, (a, b) in enumerate(zip(old, values, strict=True))
            ]
            if old == values:
                continue
        if updated is data:
            updated = deepcopy(data)
        target = updated.setdefault(member, {"rows": {}, "excluded": []})
        consume_pulse(target, key, values)
        target["rows"][key] = values
    return updated


class History:
    def __init__(self, hass, bridge):
        self.bridge = bridge
        self.detection = Detection(hass, bridge)
        # A managed write replaces the complete list. When an extra scale ID
        # exists, keep ordinary edits local and require separate manual review.
        bridge.unlisted_users = self.detection.unlisted
        bridge.adoption = self.detection.adoption
        self.store = Store(
            hass, 1, DOMAIN + suffix(bridge.data) + ".history", private=True, atomic_writes=True
        )
        self.lock = asyncio.Lock()
        self.checked = -1e9
        self.online = False
        self.closed = False
        self.problem = "waiting"
        self.last_ack = 0
        self.last_saved = 0
        self.last_added = 0
        self.conflicts = 0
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

    def users(self):
        link = self.bridge.data
        users = identities(link)
        users.update({uid: p["id"] for uid, p in self.detection.extra().items()})
        # Drain outstanding readings even after an alias target was archived.
        if self.detection.data:
            for uid, item in self.detection.data["links"].items():
                if item.get("target") in link["archive"]:
                    users.setdefault(int(uid), item["target"])
        return users

    async def recover_detected(self):
        """Finish a confirmed enrollment even after a crash between store writes."""
        if not self.detection.data:
            return
        data = self.detection.data
        for uid, profile in self.detection.extra().items():
            item = data["links"][str(uid)]
            if first := item.get("first"):
                row = [*first, *([None] * (len(METRICS) - 1))]
                await self.save(merge(self.data, [row], {uid: profile["id"]}))
                if data is self.detection.data:
                    data = deepcopy(data)
                del data["links"][str(uid)]["first"]
                self.last_saved, self.last_added = int(time.time()), 1
        if data is not self.detection.data:
            await self.detection.save(data)

    async def sync_members(self):
        """Only send confirmed device IDs. This does not start a BLE operation."""
        link = self.bridge.data
        await self.recover_detected()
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
        ) + "".join(
            f"{uid:08x}{int(len(p['screens']) > 1)}"
            for uid, p in self.detection.extra().items()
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

    def last_reading(self):
        """Newest original observation by scale time, independent of BLE attempts."""
        link = self.bridge.data
        latest = None
        active = {p["id"] for p in active_profiles(self)}
        upper = int(time.time()) + 60
        for pid, member in self.data.items():
            blocked = set(member.get("excluded", ()))
            moved = member.get("moves", {})
            at = max((int(k) for k in member["rows"] if k not in moved and int(k) not in blocked
                      and int(k) <= upper),
                     default=0)
            if at and (not latest or at > latest["at"]
                       or (at == latest["at"] and "kind" in latest and pid in active)):
                latest = {"at": at, "pulse": pulse_status(link, pid, member["rows"][str(at)])}
                if pid not in active:
                    latest["kind"] = "guest" if pid == GUEST else "archived"
        return latest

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
            "last_reading": self.last_reading(),
            "pending_pulses": sum(len(m.get("pulses", {})) for m in self.data.values()),
            "conflicts": self.conflicts,
            "problem": "receiving" if self.lock.locked() else self.problem,
            "last_ack": self.last_ack,
            "last_saved": self.last_saved,
            "last_added": self.last_added,
            "routes": self.routes,
        }

    async def load(self, hass):
        path = Path(hass.config.path(DOMAIN + "_history.json"))
        self.entities = {}
        if not self.bridge.data.get("native_sensors"):
            try:
                self.entities = await hass.async_add_executor_job(bindings, path)
            except (ValueError, OSError):
                _LOGGER.error("Cannot load history sensor mapping. Check %s", path.name)
        self.legacy = dict(self.entities)
        self.zone = await hass.async_add_executor_job(ZoneInfo, hass.config.time_zone)
        self.data = await self.store.async_load() or {}
        await self.detection.load()
        await self.recover_detected()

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
                users = self.users()
                conflicts = set()
                updated = merge(self.data, page, users, conflicts)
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
                    if row[2] is not None and str(row[1])
                    not in self.data.get(users[row[0]], {}).get("rows", {})
                ]
                await self.save(updated)
                self.last_saved = int(time.time())
                if self.bridge.data.get("local_only"):
                    # A restored mapping alone does not establish that the ID
                    # belongs to this scale. Count real weight rows only.
                    assigned = set(self.detection.assigned().values())
                    self.detection.observed_ids.update(
                        row[0] for row in page if row[0] in assigned and row[2] is not None
                        and row[1] <= self.last_saved + 15 and (users[row[0]], row[1]) in fresh
                    )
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
            self.conflicts += len(conflicts)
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
        vol.Optional("person"): str,
        vol.Optional("origin"): vol.In((1, 2)),
    }
)
@websocket_api.async_response
async def ws_history(hass, connection, msg):
    runtime = hass.data.get(DOMAIN)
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
    people = runtime.get("people") if runtime else None
    if people and entity in people.entities:
        key = people.entities[entity]
        try:
            async with runtime["lock"], runtime["second"]["lock"]:
                require(runtime is hass.data.get(DOMAIN) and
                        all(not r["history"].closed for r in people.targets), "offline")
                if edit:
                    await people.mark(key, msg)
                connection.send_result(msg["id"], people.view(key, user.is_admin))
        except (Invalid, OSError, HomeAssistantError):
            connection.send_error(msg["id"], "history", "Combined history unavailable")
        return
    if "person" in msg or "origin" in msg:
        connection.send_error(msg["id"], "history", "Invalid source")
        return
    matches = [
        r["history"] for r in instances(runtime)
        if r.get("history") and entity in r["history"].entities
    ]
    if len(matches) != 1:
        connection.send_result(msg["id"], None)
        return
    history = matches[0]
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
