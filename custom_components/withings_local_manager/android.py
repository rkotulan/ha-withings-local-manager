"""Android capture import into the HA draft. Never trust a capture as a writable roster."""

import asyncio
import re
import time
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from .model import FORMAT, require, transition, validate_profiles


def profiles(doc, zone):
    """Only these fields may leave the browser. Do not copy opaque user metadata."""
    require(isinstance(doc, dict) and doc.keys() == {"at", "identity", "firmware", "users"})
    require(type(doc["at"]) is int and 946684800000 <= doc["at"] <= (time.time() + 86400) * 1000)
    require(type(doc["firmware"]) is int and
            doc["firmware"] == (1311 if doc["identity"] else 0), "capture_model")
    require(isinstance(doc["identity"], str) and (
        (not doc["identity"] and not doc["firmware"]) or
        re.fullmatch(r"(?:[A-F0-9]{2}:){5}[A-F0-9]{2}", doc["identity"])
    ))
    require(isinstance(doc["users"], list) and 1 <= len(doc["users"]) <= 8)
    result = {}
    for u in doc["users"]:
        require(isinstance(u, dict) and u.keys() == {"id", "fn", "sn", "sx", "bd", "ht", "wt", "screens"})
        uid = u["id"]
        require(type(uid) is int and 0 < uid < 0xFFFFFFFF and uid not in result)
        require(type(u["bd"]) is int and -5364662400 <= u["bd"] <= time.time())
        require(type(u["sx"]) is int and u["sx"] in (0, 1))
        require(type(u["ht"]) in (int, float) and 0 < u["ht"] <= 3)
        require(type(u["wt"]) in (int, float) and 0 < u["wt"] <= 200)
        # Withings stores a timestamp for local midnight, not a UTC date.
        birth = datetime.fromtimestamp(u["bd"], zone).date().isoformat()
        result[uid] = {
            "id": uuid4().hex,
            "name": u["fn"],
            "initials": u["sn"],
            "sex": ("male", "female")[u["sx"]],
            "birth_date": birth,
            "height_cm": round(u["ht"] * 100, 4),
            "weight_kg": u["wt"],
            "screens": u["screens"],
        }
    validate_profiles(list(result.values()))
    return result


def context(runtime):
    """Invalidate reviews if assignments change without a draft revision change."""
    bridge = runtime["bridge"]
    if not bridge:
        return "", {}, set()
    link = bridge.data
    require(not link.get("pending") and not link.get("screens_unconfirmed"), "pending")
    info = bridge.info or {}
    identity = (link.get("scale_identity") or info.get("identity") or
                link.get("scale_address") or info.get("address") or "")
    base = link["base"]
    known = {u["id"]: p["id"] for p, u in zip(base["profiles"], base["users"], strict=True)}
    known.update({uid: p["id"] for uid, p in runtime["history"].detection.extra().items()})
    return identity, known, {u["id"] for _, u in link["archive"].values()}


def discard(runtime, token):
    review = runtime.get("android_review")
    if review and review[4]["token"] == token:
        runtime.pop("android_review")[5].cancel()


def preview(runtime, msg, connection, timezone):
    current = runtime["state"]
    require(msg.get("revision") == current["revision"] and not msg.get("sync"), "stale")
    doc = msg.get("data")
    imported = profiles(doc, ZoneInfo(timezone))
    identity, known, archived = ctx = context(runtime)
    verified = bool(identity and doc["identity"])
    draft = {p["id"]: p for p in current["profiles"]}
    if verified:
        require(doc["identity"] == identity, "wrong_scale")
    elif runtime["bridge"]:
        # A capture may have started after the device identification frame.
        # Require a matching ID and initials before showing an unverified review.
        require(any(draft.get(known.get(uid), {}).get("initials") == p["initials"]
                    for uid, p in imported.items()), "wrong_scale")
    by_initials = {p["initials"]: p for p in draft.values()}
    rows, seen = [], set()
    for uid, new in imported.items():
        pid = known.get(uid)
        match = by_initials.get(new["initials"])
        old = draft.get(pid)
        reason = "known" if pid else "new"
        if uid in archived:
            reason = "archived"
        elif not pid and match:
            # Repeat an unbound draft import only if these details still agree.
            if (match["id"] not in known.values() and
                    all(match[k] == new[k] for k in ("name", "birth_date", "sex"))):
                old, pid, reason = match, match["id"], "draft"
            else:
                reason = "conflict"
        elif pid and (sum(known.get(key) == pid for key in imported) > 1
                      or (match and match["id"] != pid)
                      or (not verified and (not old or old["initials"] != new["initials"]))):
            reason = "conflict"
        if pid:
            seen.add(pid)
            new["id"] = pid
        rows.append({"before": old, "after": new, "reason": reason})
    review = {"token": uuid4().hex, "rows": rows, "verified": verified,
              "at": doc["at"], "kept": sum(p not in seen for p in draft)}
    if previous := runtime.get("android_review"):
        discard(runtime, previous[4]["token"])
    timer = asyncio.get_running_loop().call_later(600, discard, runtime, review["token"])
    runtime["android_review"] = (connection, time.monotonic() + 600, current["revision"], ctx, review, timer)
    return review


def apply_review(runtime, msg, connection):
    item = runtime.get("android_review")
    require(item and item[0] is connection and item[4]["token"] == msg.get("token"), "stale")
    require(msg.get("confirmed") is True and not msg.get("sync"))
    current = runtime["state"]
    require(time.monotonic() < item[1] and item[2] == current["revision"] == msg.get("revision")
            and item[3] == context(runtime), "stale")
    data = msg.get("data")
    require(isinstance(data, dict) and data.keys() == {"selected"})
    indices = data["selected"]
    rows = item[4]["rows"]
    require(isinstance(indices, list) and 1 <= len(indices) <= len(rows))
    require(all(type(i) is int and 0 <= i < len(rows) for i in indices))
    require(len(set(indices)) == len(indices))
    merged = {p["id"]: p for p in current["profiles"]}
    for index in sorted(indices):
        row = rows[index]
        require(row["reason"] in ("new", "known", "draft") and row["before"] != row["after"], "roster")
        p = row["after"]
        merged[p["id"]] = p
    require(len(merged) <= 8, "capture_full")
    return transition(current, {
        "action": "import", "revision": current["revision"],
        "data": {"format": FORMAT, "profiles": list(merged.values())},
    })
