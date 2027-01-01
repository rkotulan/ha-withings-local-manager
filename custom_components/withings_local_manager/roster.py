"""Encode Body Smart settings using a trusted, previously exported roster."""

import json
import secrets
import struct
import unicodedata
from copy import deepcopy
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from .model import require, validate_profiles

SCREEN = {
    "weight": (66, 11),
    "fat_mass": (116, 1),
    "muscle_mass": (54, 16),
    "visceral_fat": (302, 22),
    "heart_rate": (118, 3),
}


def frame(cmd, body):
    return struct.pack(">BHH", 1, cmd, len(body)) + body


def parts(cmd, items, limit):
    end = b"\x01\x00\x00\x00"
    for i in range(0, len(items), limit):
        chunk = b"".join(items[i : i + limit])
        if i + limit >= len(items):
            chunk += end
        yield frame(cmd, chunk)


def encode(base, write_users):
    """Emit complete settings groups. Pure screen edits omit the users command."""
    profiles = validate_profiles(base["profiles"])
    users = base["users"]
    require(profiles and len(profiles) == len(users), "roster")
    ids = [u["id"] for u in users]
    require(
        len(set(ids)) == len(ids)
        and all(type(i) is int and 0 < i < 0xFFFFFFFF for i in ids),
        "roster",
    )
    out = bytearray()
    if write_users:
        doc = {"status": 0, "body": {"sp": {"users": users}}}
        raw = (
            json.dumps(
                doc, separators=(",", ":"), allow_nan=False, ensure_ascii=False
            ).encode()
            + b"\\0"
        )
        require(len(raw) <= 4096, "roster")
        chunks = [raw[i : i + 64] for i in range(0, len(raw), 64)]
        out += b"".join(
            parts(
                269,
                [struct.pack(">HHB", 274, len(c) + 1, len(c)) + c for c in chunks],
                2,
            )
        )
    rows = []
    for group in zip_levels(profiles):
        for index, screen in group:
            code, kind = SCREEN[screen]
            rows.append(
                struct.pack(">HHIIIIBB", 1302, 18, code, ids[index], 0, 0, kind, 1)
            )
    out += b"".join(parts(1292, rows, 8))
    return out.hex()


def zip_levels(profiles):
    for pos in range(max(len(p["screens"]) for p in profiles)):
        yield [
            (i, p["screens"][pos])
            for i, p in enumerate(profiles)
            if pos < len(p["screens"])
        ]


def device_name(name):
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    text = "".join(ch for ch in text if ch.isalnum() or ch in " -").strip()
    require(bool(text) and len(text) <= 16, "device_name")
    return text


def build(base, profiles, zone, now, archive=None, *, detected=None):
    """Keep unknown device fields and stable IDs, including on backup restoration."""
    validate_profiles(profiles)
    require(profiles, "empty")
    previous = {
        p["id"]: (p, u) for p, u in zip(base["profiles"], base["users"], strict=True)
    }
    # A first write may start without a full backup. Every single ID must
    # then come from an existing, verified assignment on this scale.
    require(any(p["id"] in previous for p in profiles) or
            (not previous and detected and set(detected) == {p["id"] for p in profiles}), "roster")
    known = {**(archive or {}), **previous}
    allocated = {u["id"] for _, u in known.values()}
    # An observed user already exists on the device. Only the server-side
    # detection store may supply these IDs, never a draft or an import.
    detected = detected or {}
    require(not known.keys() & detected.keys()
            and detected.keys() <= {p["id"] for p in profiles}, "roster")
    for uid in detected.values():
        require(type(uid) is int and 0 < uid < 0xFFFFFFFF and uid not in allocated, "roster")
        allocated.add(uid)
    users = []
    for p in profiles:
        old, original = known.get(p["id"], ({}, {}))
        row = deepcopy(original)
        if not old:
            uid = detected.get(p["id"])
            if uid is None:
                uid = secrets.randbelow(0xFFFFFFFE) + 1
                while uid in allocated:
                    uid = secrets.randbelow(0xFFFFFFFE) + 1
                allocated.add(uid)
            row.update(id=uid, fm=3, cr=now, att=0, ft=[])
        if p["name"] != old.get("name"):
            row["fn"] = device_name(p["name"])
        if p["sex"] != old.get("sex"):
            require(p["sex"] in ("male", "female"), "details")
            row["sx"] = int(p["sex"] == "female")
        if p["birth_date"] != old.get("birth_date"):
            require(p["birth_date"], "details")
            birth = datetime.combine(
                date.fromisoformat(p["birth_date"]), time(), ZoneInfo(zone)
            )
            row["bd"] = int(birth.timestamp())
            row["agt"] = round((now - row["bd"]) / (365.25 * 86400), 5)
        for key, dest, divisor in (
            ("initials", "sn", None),
            ("height_cm", "ht", 100),
            ("weight_kg", "wt", 1),
        ):
            if p[key] != old.get(key):
                row[dest] = p[key] if not divisor else p[key] / divisor
        require(p["weight_kg"] <= 200 and row["sn"] == p["initials"], "roster")
        users.append(row)
    result = {"profiles": deepcopy(profiles), "users": users}
    mode = (
        "profiles"
        if users != base["users"]
        else ("screens" if profiles != base["profiles"] else "same")
    )
    return mode, result


def summary(base, profiles):
    before = {p["id"]: p for p in base["profiles"]}
    after = {p["id"]: p for p in profiles}
    return {
        "added": [p["initials"] for k, p in after.items() if k not in before],
        "removed": [p["initials"] for k, p in before.items() if k not in after],
        "edited": [
            p["initials"] for k, p in after.items() if k in before and p != before[k]
        ],
        "screens": sum(len(p["screens"]) for p in profiles),
    }
