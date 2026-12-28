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
            isinstance(member, dict) and set(member) <= {"rows", "excluded", "moves"}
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
                require(dest["rows"][key][0] == values[0], "collision")
                continue
            dest["rows"][key] = list(values)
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
