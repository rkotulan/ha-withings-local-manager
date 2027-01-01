"""Reversible attribution, independent of the scale's immutable observations."""

import time
from copy import deepcopy

from .model import require

GUEST = "guest"
FORMAT = "withings-local-history/1"
METRICS = (
    "weight",
    "fat_mass",
    "muscle_mass",
    "water",
    "bone_mass",
    "heart_rate",
    "visceral_fat",
    "bmr",
    "metabolic_age",
    "fat_ratio",
    "fat_free_mass",
)


PULSE = METRICS.index("heart_rate")
PENDING_LIMIT = 256


def same_weight(a, b):
    """Allow float32 / JSON rounding up to 0.05 g."""
    return abs(a - b) <= 0.00005


def attach_pulse(member, key, bpm):
    """Only original scale timestamps qualify. Never create a weight or use a moved row."""
    row = member["rows"].get(key)
    if row is not None:
        if not row[PULSE]:
            row[PULSE] = bpm
        return
    pending = member.setdefault("pulses", {})
    pending.setdefault(key, bpm)
    if len(pending) > PENDING_LIMIT:
        del pending[min(pending, key=int)]


def consume_pulse(member, key, values):
    pending = member.get("pulses")
    if pending and key in pending:
        # Match the ESP queue's first valid value rule even across an ACK.
        values[PULSE] = pending.pop(key)
        if not pending:
            del member["pulses"]


def pulse_status(link, profile, values):
    """Report the observation separately from current screen settings and BLE."""
    if profile == GUEST:
        return None
    bpm = values[PULSE]
    if bpm is not None and bpm > 0:
        return {"state": "received", "bpm": bpm}
    current = next((p for p in link["base"]["profiles"] if p["id"] == profile), None)
    if (not current or not current.get("screens") or link.get("local_only")
            or link.get("screens_unconfirmed") or link.get("pending")):
        return {"state": "missing", "setting": "unknown"}
    # A later edit to the profile cannot tell us what was enabled at weigh-in.
    return {"state": "missing", "setting": "on" if "heart_rate" in current["screens"] else "off"}


def valid_values(values):
    require(isinstance(values, list) and len(values) == len(METRICS))
    require(
        all(v is None or (type(v) in (float, int) and 0 <= v < 1e17) for v in values)
    )
    require(values[0] is not None and 0 < values[0] <= 200)


def projected(data, profile):
    """Keep the original row, show just weight and time at its destination."""
    own = data.get(profile, {})
    rows = dict(own.get("rows", {}))
    blocked = set(own.get("excluded", []))
    blocked.update(int(key) for key in own.get("moves", {}))
    for member in data.values():
        for key, target in member.get("moves", {}).items():
            if target == profile:
                # Prefer a real reading that arrived after a manual attribution.
                rows.setdefault(
                    key, [member["rows"][key][0]] + [None] * (len(METRICS) - 1)
                )
    return rows, blocked


def move(data, source, at, target, active):
    require(type(at) is int and source in data and str(at) in data[source]["rows"])
    key = str(at)
    if target:
        require(target in active and target != source)
        require(key not in projected(data, target)[0], "collision")
    updated = deepcopy(data)
    member = updated[source]
    moves = member.setdefault("moves", {})
    if target:
        require(key not in moves, "stale")
        moves[key] = target
    else:
        require(key in moves, "stale")
        del moves[key]
    return updated


def restore(data, doc, known):
    """Validate the entire archive and merge missing data without replacing newer edits."""
    require(isinstance(doc, dict) and doc.get("format") == FORMAT)
    incoming = doc.get("data")
    require(isinstance(incoming, dict) and set(incoming) <= known | {GUEST}, "roster")
    result = deepcopy(data)
    upper = int(time.time()) + 60
    count = 0
    for profile, member in incoming.items():
        require(
            isinstance(member, dict) and set(member) <= {"rows", "excluded", "moves", "pulses"}
        )
        rows, excluded, moves = (
            member.get("rows"),
            member.get("excluded"),
            member.get("moves", {}),
        )
        require(
            isinstance(rows, dict)
            and isinstance(excluded, list)
            and isinstance(moves, dict)
        )
        require(all(type(ts) is int and 946684800 <= ts <= upper for ts in excluded))
        require(set(moves) <= set(rows))
        dest = result.setdefault(profile, {"rows": {}, "excluded": []})
        pending = member.get("pulses", {})
        require(isinstance(pending, dict) and len(pending) <= PENDING_LIMIT)
        for key, bpm in pending.items():
            require(profile != GUEST and key not in rows and isinstance(key, str)
                    and key.isascii() and key.isdigit() and len(key) <= 10
                    and str(int(key)) == key and 946684800 <= int(key) <= upper)
            require(type(bpm) in (float, int) and 0 < bpm < 1e17)
            attach_pulse(dest, key, bpm)
        for key, values in rows.items():
            require(
                isinstance(key, str)
                and key.isascii()
                and key.isdigit()
                and len(key) <= 10
            )
            require(str(int(key)) == key and 946684800 <= int(key) <= upper)
            valid_values(values)
            if profile == GUEST:
                require(all(value is None for value in values[1:]))
            if key in moves:
                require(moves[key] in known and moves[key] != profile)
            if key in dest["rows"]:
                require(same_weight(dest["rows"][key][0], values[0]), "collision")
                if values[PULSE]:
                    attach_pulse(dest, key, values[PULSE])
                continue
            dest["rows"][key] = list(values)
            consume_pulse(dest, key, dest["rows"][key])
            count += 1
            if key in moves:
                dest.setdefault("moves", {})[key] = moves[key]
        dest["excluded"] = sorted(
            set(dest["excluded"])
            | {
                ts
                for ts in excluded
                if str(ts) not in data.get(profile, {}).get("rows", {})
            }
        )
    occupied = set()
    for source, member in result.items():
        for key, target in member.get("moves", {}).items():
            require((target, key) not in occupied, "collision")
            # A late original can coexist with an older manual assignment
            # in one archive. Do not create a new collision while merging.
            if key in result.get(target, {}).get("rows", {}):
                require(
                    any(
                        key in snapshot.get(target, {}).get("rows", {})
                        and snapshot.get(source, {}).get("moves", {}).get(key) == target
                        for snapshot in (data, incoming)
                    ),
                    "collision",
                )
            occupied.add((target, key))
    return result, count
