"""Passive enrollment. The routing table for readings never becomes a scale roster."""

import json
import time
import unicodedata
from copy import deepcopy
from uuid import uuid4

from homeassistant.components import persistent_notification
from homeassistant.helpers.storage import Store

from .bridge import persist
from .const import DOMAIN, PANEL
from .model import Invalid, require, validate_profiles
from .records import METRICS
from .scales import suffix


def known(link):
    return {u["id"] for u in link["base"]["users"]} | {
        u["id"] for _, u in link["archive"].values()
    }


def active_profiles(history):
    base = history.bridge.data["base"]["profiles"]
    detection = getattr(history, "detection", None)
    if not detection:
        return base
    unique = {p["id"]: p for p in base}
    for profile in detection.extra().values():
        unique.setdefault(profile["id"], profile)
    return list(unique.values())


async def bind_draft(bridge, profile, row):
    """Commit a read-only mapping and its first sample as a single transaction."""
    link = deepcopy(bridge.data)
    require(link.get("local_only") and "first_sample" not in link, "pending")
    base = link["base"]
    base["profiles"] = validate_profiles([*base["profiles"], profile])
    base["users"].append({"id": row[0], "sn": profile["initials"]})
    link.setdefault("learned_ids", []).append(row[0])
    link["first_sample"] = row
    await bridge.commit(link)


def local_profile(fields, occupied):
    """Create an HA reader. Initials are local labels, never device identifiers."""
    require(isinstance(fields, dict) and set(fields) == {
        "name", "birth_date", "sex", "height_cm", "weight_kg", "details",
    })
    require(type(fields["details"]) is bool and isinstance(fields["name"], str))
    require(fields["birth_date"], "date")
    name = fields["name"].strip()
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    initials = "".join(c for c in ascii_name.upper() if c.isalnum())[:3]
    if not initials or initials in occupied:
        initials = next(f"P{i:02}" for i in range(1, 100) if f"P{i:02}" not in occupied)
    profile = validate_profiles([{
        "id": uuid4().hex, "name": name, "initials": initials,
        "birth_date": fields["birth_date"], "sex": fields["sex"],
        "height_cm": fields["height_cm"], "weight_kg": fields["weight_kg"],
        "screens": ["weight", "heart_rate"] if fields["details"] else ["weight"],
    }])[0]
    require(profile["weight_kg"] <= 200)
    return profile


class Detection:
    def __init__(self, hass, bridge):
        self.bridge = bridge
        self.hass = hass
        self.notice_id = DOMAIN + "_new_user" + ("_2" if bridge.data.get("secondary") else "")
        self.notified = set()
        self.store = Store(hass, 1, DOMAIN + suffix(bridge.data) + ".detection",
                           private=True, atomic_writes=True)
        self.enabled = False
        self.checked = False
        self.local_drafts = None
        self.observed_ids = set()
        self.data = None

    def identity(self):
        return self.bridge.data.get("scale_identity") or self.bridge.data.get("scale_address")

    async def load(self):
        data = await self.store.async_load()
        if data and data["identity"] == self.identity():
            self.data = data

    async def save(self, data):
        await persist(self.store, data)
        self.data = data
        self.update_notice()

    def update_notice(self, *, closing=False):
        """One generic HA notice per scale. Never include personal data."""
        tokens = set() if closing else {v["token"] for v in self.pending().values()}
        if tokens - self.notified:
            cs = self.hass.config.language.startswith("cs")
            title = "Nalezen nový uživatel váhy" if cs else "New scale user detected"
            action = "Otevřít profily" if cs else "Open profiles"
            if self.bridge.data.get("secondary"):
                action = ("Vybrat druhou váhu a otevřít profily" if cs
                          else "Select the second scale and open Profiles")
            persistent_notification.async_create(
                self.hass, f"[{action}](/{PANEL})", title, self.notice_id
            )
        elif not tokens and self.notified:
            persistent_notification.async_dismiss(self.hass, self.notice_id)
        self.notified = tokens

    def extra(self):
        """A real roster or archive takes precedence over a local association."""
        link = self.bridge.data
        if not self.data or self.data["identity"] != self.identity():
            return {}
        blocked = known(link)
        profiles = {p["id"]: p for p in link["base"]["profiles"]}
        base_ids = set(profiles)
        for uid, item in self.data["links"].items():
            if int(uid) not in blocked and (profile := item.get("profile")):
                profiles.setdefault(profile["id"], profile)
        if link.get("local_only") and self.local_drafts:
            for p in self.local_drafts():
                if p["id"] in profiles and p["id"] not in base_ids:
                    profiles[p["id"]] = p
        result = {}
        for uid, item in self.data["links"].items():
            if int(uid) in blocked:
                continue
            profile = profiles.get(item["profile"]["id"] if "profile" in item else item["target"])
            if profile:
                result[int(uid)] = profile
        return result

    def pending(self):
        if not self.data or self.data["identity"] != self.identity():
            return {}
        blocked = known(self.bridge.data)
        return {k: v for k, v in self.data["pending"].items() if int(k) not in blocked}

    def unlisted(self):
        return bool(self.pending() or self.extra() or self.ignored())

    def ignored(self):
        if not self.data or self.data["identity"] != self.identity():
            return set()
        blocked = known(self.bridge.data)
        return {key for key in self.data["ignored"] if int(key) not in blocked}

    def readers(self):
        return {p["id"]: p for uid, p in self.extra().items()
                if "profile" in self.data["links"][str(uid)]}

    def assigned(self):
        base = self.bridge.data["base"]
        return {p["id"]: u["id"] for p, u in zip(base["profiles"], base["users"], strict=True)}

    def unverified(self):
        link = self.bridge.data
        if not link.get("local_only"):
            return []
        seen = self.observed_ids.union(link.get("learned_ids", ()))
        return [pid for pid, uid in self.assigned().items() if uid not in seen]

    def adoption(self, profiles):
        """Only take over a complete, one-to-one roster with unchanged known members."""
        extra = self.extra()
        if self.bridge.data.get("local_only"):
            ids = self.assigned()
            require(self.enabled and self.checked and not self.unverified() and not self.pending() and not self.ignored()
                    and len(extra) == len(self.readers()) and not self.bridge.data.get("first_sample"),
                    "incomplete")
            for uid, p in extra.items():
                require(p["id"] not in ids, "incomplete")
                ids[p["id"]] = uid
            require(ids and len(ids) == len(profiles) == len(set(ids.values()))
                    and ids.keys() == {p["id"] for p in profiles}, "incomplete")
            return ids
        if not self.unlisted():
            return {}
        require(not self.pending() and not self.ignored() and extra, "incomplete")
        require(self.enabled and not self.bridge.data.get("local_only"), "disabled")
        require(len(self.readers()) == len(extra), "incomplete")
        current = self.bridge.data["base"]["profiles"]
        require(profiles[:len(current)] == current and len(profiles) == len(current) + len(extra)
                and {p["id"] for p in profiles[len(current):]} == self.readers().keys(), "incomplete")
        return {p["id"]: uid for uid, p in extra.items()}

    def targets(self, state):
        link = self.bridge.data
        profiles = {p["id"]: p for p in link["base"]["profiles"]}
        for p in self.extra().values():
            if "initials" in p:
                profiles.setdefault(p["id"], p)
        if link.get("local_only"):
            for p in state["profiles"]:
                if p["id"] not in link["archive"]:
                    profiles.setdefault(p["id"], p)
        return profiles

    def view(self, state):
        # Admin only. A single-use random token replaces the device ID in the panel.
        extra = self.extra()
        try:
            ready = bool(self.adoption(state["profiles"]))
            if self.bridge.data.get("local_only"):
                ready = ready and set(state.get("prepared", [])) == {p["id"] for p in state["profiles"]}
        except Invalid:
            ready = False
        linked = []
        for uid, profile in extra.items():
            local = "profile" in self.data["links"][str(uid)]
            summary = {"name": profile["name"], "local": local}
            if local and "birth_date" in profile:  # Older links only have a name.
                for field in ("birth_date", "sex", "height_cm", "weight_kg"):
                    summary[field] = profile[field]
            linked.append(summary)
        return {
            "enabled": self.enabled,
            "can_review": ready,
            "assigned": list(self.assigned()),
            "unverified": self.unverified(),
            "readers": list(self.readers().values()),
            "ignored": bool(self.ignored()),
            "rechecking": bool(self.ignored() and self.ignored() <= self.data.get("recheck", {}).keys()),
            "checked": self.checked,
            "local_only": bool(self.bridge.data.get("local_only")),
            "mapped": bool(self.bridge.data["base"]["users"]),
            "pending": list(self.pending().values()),
            "linked": linked,
            "full": len(self.bridge.data["base"]["users"]) + len(extra) >= 8,
            "targets": [{"id": p["id"], "name": p["name"], "initials": p["initials"]}
                        for p in self.targets(state).values()],
        }

    async def poll(self):
        info = self.bridge.info
        if not (info and info["history"] and not info["users"] and self.identity()):
            return
        now = int(time.time())
        data = self.data or {"identity": self.identity(), "since": now,
                             "pending": {}, "links": {}, "ignored": []}
        require(data["identity"] == self.identity(), "wrong_scale")
        raw = await self.bridge.call("discover_users", payload=str(data["since"]))
        self.enabled = raw is not None
        self.checked = True
        if not self.enabled:  # Older firmware still supports manual enrollment.
            return
        page = json.loads(raw)
        require(isinstance(page, list) and len(page) <= 8)
        updated = deepcopy(data)
        updated["pending"] = self.pending()
        blocked = known(self.bridge.data)
        for row in page:
            require(isinstance(row, list) and len(row) == 3)
            uid, at, kg = row
            require(type(uid) is int and 0 < uid < 0xFFFFFFFF)
            require(type(at) is int and type(kg) in (float, int) and 0 < kg <= 200)
            key = str(uid)
            if (not data["since"] <= at <= now + 60 or uid in blocked
                    or key in data["links"]
                    or key in updated["pending"]):
                continue
            if key in data["ignored"]:
                since = data.get("recheck", {}).get(key)
                if since is None or at < since:
                    continue
                updated["ignored"].remove(key)
                del updated["recheck"][key]
            require(len(updated["pending"]) < 8, "roster")
            updated["pending"][key] = {"token": uuid4().hex, "at": at, "kg": kg}
        if updated != self.data:
            await self.save(updated)
        if page:
            await self.bridge.call("discover_ack", payload=raw)

    async def decide(self, msg, state, ledger):
        require(msg.get("confirmed") is True and not msg.get("sync"))
        if msg["action"] == "recheck_users":
            # Keep the write guard until a new reading replaces each ignored ID
            # with a pending offer. Older offers have no saved personal data.
            ignored = self.ignored()
            require(ignored, "stale")
            updated = deepcopy(self.data)
            for key in ignored:
                updated.setdefault("recheck", {}).setdefault(key, int(time.time()))
            await self.save(updated)
            return
        match = next(((k, v) for k, v in self.pending().items()
                      if v["token"] == msg.get("token")), None)
        require(match, "stale")
        key, sample = match
        updated = deepcopy(self.data)
        del updated["pending"][key]
        if msg["action"] == "ignore_user":
            updated["ignored"].append(key)
        else:
            require(not self.view(state)["full"], "roster")
            require(not self.bridge.data.get("pending"), "pending")
            item = {"first": [int(key), sample["at"], sample["kg"]]}
            if "target" in msg:
                profile = self.targets(state).get(msg["target"])
                require("data" not in msg and profile, "stale")
                member = ledger.get(profile["id"], {})
                require(str(sample["at"]) not in member.get("rows", {}), "same_time")
                if (profile not in self.bridge.data["base"]["profiles"]
                        and profile not in self.extra().values()):
                    # The read-only wizard can have an unassigned HA draft.
                    # Use its normal exportable mapping and recovery path.
                    await bind_draft(self.bridge, profile, item["first"] + [None] * (len(METRICS) - 1))
                    await self.save(updated)
                    return
                item["target"] = msg["target"]
            else:
                occupied = {p.get("initials") for p in [
                    *self.targets(state).values(), *state["profiles"], *self.extra().values()
                ]}
                item["profile"] = local_profile(msg.get("data"), occupied)
            updated["links"][key] = item
        # Persist the decision and first observation together before changing routes.
        await self.save(updated)
