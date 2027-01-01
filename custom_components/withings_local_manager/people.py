"""Confirmed HA people. Scale ledgers and device IDs remain independent."""

import time
import unicodedata
from datetime import datetime
from uuid import uuid4

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from .bridge import persist
from .const import DOMAIN
from .model import Invalid, require, transition, validate_profiles
from .records import projected, pulse_status

FIELDS = ("name", "birth_date", "sex", "height_cm", "weight_kg")


def match_key(profile):
    birth = profile.get("birth_date")
    name = " ".join(unicodedata.normalize("NFC", profile["name"]).casefold().split())
    return (name, birth) if name and birth else None


def members(runtime):
    link = runtime["bridge"].data
    drafts = {p["id"]: p for p in runtime["state"]["profiles"]}
    result = {}
    for p, user in zip(link["base"]["profiles"], link["base"]["users"], strict=True):
        # A local mapping may subsequently have a birth date added in HA.
        if link.get("local_only"):
            p = drafts.get(p["id"], p)
        result[p["id"]] = (p, user["id"])
    return result


def draft_status(runtime, profile, fields):
    link = runtime["bridge"].data
    if link.get("local_only"):
        return "local"
    if link["pending"] or link.get("screens_unconfirmed"):
        return "pending"
    draft = next((p for p in runtime["state"]["profiles"] if p["id"] == profile["id"]), None)
    if draft != profile:
        return "prepared" if draft and all(draft[k] == fields[k] for k in FIELDS) else "conflict"
    return "same" if all(profile[k] == fields[k] for k in FIELDS) else "different"


class People:
    def __init__(self, hass, root):
        self.targets = (root, root["second"])
        self.store = Store(hass, 1, DOMAIN + ".people", private=True, atomic_writes=True)
        self.data = {}
        self.sensors, self.entities = {}, {}
        self.listeners = set()
        self.snapshot = None
        self.revision = uuid4().hex

    async def load(self):
        self.data = await self.store.async_load() or {}
        for runtime in self.targets:
            runtime["history"].listeners.add(self.notify)

    def notify(self):
        for listener in tuple(self.listeners):
            listener()

    def scale_ids(self):
        return [r["bridge"].data.get("scale_identity") for r in self.targets]

    def linked(self):
        """Resolve only the original pair of scales, HA profiles and device users."""
        tables = [members(r) for r in self.targets]
        identities = self.scale_ids()
        return {
            key: person for key, person in self.data.items()
            if person["scales"] == identities and all(
                pid in table and table[pid][1] == uid
                for table, pid, uid in zip(tables, person["profiles"], person["users"], strict=True)
            )
        }

    def overview(self):
        tables = [members(r) for r in self.targets]
        scales = self.scale_ids()
        current = (scales, tables, [r["state"]["revision"] for r in self.targets], self.data)
        if current != self.snapshot:
            self.snapshot = current
            self.revision = uuid4().hex
        linked = self.linked()
        used = [{person["profiles"][i] for person in linked.values()} for i in range(2)]
        choices = [
            [p for pid, (p, _) in table.items() if pid not in used[i]]
            for i, table in enumerate(tables)
        ]
        candidates = [
            [a["id"], b["id"]] for a in choices[0] for b in choices[1]
            if match_key(a) and match_key(a) == match_key(b)
        ]
        return {
            "revision": self.revision, "choices": choices, "candidates": candidates,
            "people": [
                {"id": key, **person["fields"],
                 "members": [table[pid][0] for table, pid in zip(tables, person["profiles"], strict=True)],
                 "status": [draft_status(runtime, table[pid][0], person["fields"])
                            for runtime, table, pid in zip(self.targets, tables, person["profiles"], strict=True)],
                 "weight": self.sensors.get(key, {}).get("weight")}
                for key, person in linked.items()
            ],
        }

    def rows(self, person):
        for index, (runtime, pid) in enumerate(zip(self.targets, person["profiles"], strict=True), 1):
            history = runtime["history"]
            values, excluded = projected(history.data, pid)
            moved = history.data.get(pid, {}).get("moves", {})
            for stamp, row in values.items():
                at = int(stamp)
                yield at, index, row, at in excluded, stamp in moved

    def latest(self, person):
        # Prefer the first scale on an exact tie. Never mix fields from two readings.
        return max((row for row in self.rows(person) if not row[3]),
                   key=lambda row: (row[0], -row[1]), default=None)

    def view(self, key, admin, offset=None):
        person = self.linked().get(key)
        require(person, "stale")
        zone = self.targets[0]["history"].zone
        now = int(time.time())
        rows = sorted(
            (row for row in self.rows(person)
             if offset is not None or now - 32 * 86400 <= row[0] <= now + 60),
            key=lambda row: (row[0], -row[1]),
        )
        if offset is not None:
            def pulse(origin, at, row):
                runtime = self.targets[origin - 1]
                pid = person["profiles"][origin - 1]
                if str(at) not in runtime["history"].data.get(pid, {}).get("rows", {}):
                    return None  # Manual attribution transfers weight and time only.
                return pulse_status(runtime["bridge"].data, pid, row)

            return {"total": len(rows), "offset": offset, "person": key, "rows": [
                {"at": at, "origin": origin, "kg": row[0], "excluded": excluded,
                 "moved": moved, "pulse": pulse(origin, at, row) if admin else None}
                for at, origin, row, excluded, moved in rows[::-1][offset:offset + 25]
            ]}
        entries = []
        legacy = {}
        for at, origin, row, excluded, moved in rows:
            wall = datetime.fromtimestamp(at, zone).strftime("%Y-%m-%d %H:%M:%S")
            item = [at, row[0], wall, origin, excluded, moved]
            entries.append(item)
            if at not in legacy or not excluded:
                legacy[at] = item
        return {
            "person": key, "entries": entries,
            "rows": [item[:3] for item in legacy.values()],
            "excluded": [at for at, item in legacy.items() if item[4]],
            "moved": [at for at, item in legacy.items() if item[5]],
            "online": all(r["history"].online for r in self.targets), "editable": admin,
        }

    async def mark(self, key, msg):
        person = self.linked().get(key)
        require(person and msg.get("person", key) == key, "stale")
        at = msg.get("at")
        require(type(at) is int and type(msg.get("exclude")) is bool)
        matches = [origin for stamp, origin, *_ in self.rows(person)
                   if stamp == at and origin == msg.get("origin", origin)]
        require(len(matches) == 1, "stale")
        i = matches[0] - 1
        await self.targets[i]["history"].mark(person["profiles"][i], at, msg["exclude"])

    async def apply(self, msg):
        view = self.overview()
        action = msg["action"]
        if action == "list":
            return view
        key = msg.get("person")
        if action == "readings":
            return self.view(key, True, msg.get("offset", 0))
        require(msg.get("revision") == self.revision, "stale")
        require(msg.get("confirmed") is True)
        require(all(self.scale_ids()) and len(set(self.scale_ids())) == 2, "wrong_scale")
        changed = dict(self.data)
        if action == "link":
            pair = msg.get("profiles")
            require(pair in view["candidates"], "stale")
            rows = [members(r)[pid] for r, pid in zip(self.targets, pair, strict=True)]
            changed[uuid4().hex] = {
                "scales": self.scale_ids(), "profiles": pair,
                "users": [uid for _, uid in rows],
                "fields": {k: rows[0][0][k] for k in FIELDS},
            }
        else:
            person = self.linked().get(key)
            require(person, "stale")
            if action == "unlink":
                del changed[key]
            elif action == "edit":
                fields = msg.get("fields")
                require(isinstance(fields, dict) and set(fields) == set(FIELDS) and fields["birth_date"])
                reference = members(self.targets[0])[person["profiles"][0]][0]
                validate_profiles([{**reference, **fields}])
                changed[key] = dict(person, fields=fields)
            elif action == "draft":
                i = msg["origin"] - 1
                runtime = self.targets[i]
                bridge, state = runtime["bridge"], runtime["state"]
                require(not bridge.data.get("local_only"), "disabled")
                require(not bridge.data["pending"] and not bridge.data.get("screens_unconfirmed"), "pending")
                pid = person["profiles"][i]
                profile = next((p for p in state["profiles"] if p["id"] == pid), None)
                require(profile and profile == members(runtime)[pid][0], "stale")
                data = {**profile, **person["fields"]}
                del data["id"]
                updated = transition(state, {"revision": state["revision"], "action": "edit",
                                             "target": pid, "data": data})
                require(updated is not state, "same")
                updated["review_required"] = True
                await persist(runtime["store"], updated)
                runtime["state"] = updated
                return self.overview()
        await persist(self.store, changed)
        self.data = changed
        self.notify()
        return self.overview()


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/people",
    vol.Required("action"): vol.In(("list", "link", "unlink", "edit", "draft", "readings")),
    vol.Optional("person"): str,
    vol.Optional("profiles"): vol.All([str], vol.Length(min=2, max=2)),
    vol.Optional("origin"): vol.In((1, 2)),
    vol.Optional("fields"): dict,
    vol.Optional("confirmed"): bool,
    vol.Optional("revision"): str,
    vol.Optional("offset"): vol.All(int, vol.Range(min=0)),
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_people(hass, connection, msg):
    runtime = hass.data.get(DOMAIN)
    try:
        require(runtime and "people" in runtime, "offline")
        people = runtime["people"]
        async with runtime["lock"], runtime["second"]["lock"]:
            require(runtime is hass.data.get(DOMAIN) and
                    all(not r["history"].closed for r in people.targets), "offline")
            connection.send_result(msg["id"], await people.apply(msg))
    except Invalid as err:
        connection.send_error(msg["id"], str(err), "Change rejected")
    except (ValueError, KeyError, TypeError):
        connection.send_error(msg["id"], "invalid", "Invalid person")
    except (OSError, HomeAssistantError):
        connection.send_error(msg["id"], "storage", "People storage unavailable")
