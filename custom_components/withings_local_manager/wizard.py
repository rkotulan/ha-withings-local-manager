"""Read-only pairing and measurement evidence for the administrator wizard."""

import re
import time
from uuid import uuid4

from .bridge import ADDRESS
from .model import Invalid, require
from .records import GUEST

SERVICE = re.compile(r"00000020-5749-5448-0010-([a-f0-9]{12})", re.IGNORECASE)
PLACEHOLDERS = {
    "00:00:00:00:00:00",
    "FF:FF:FF:FF:FF:FF",
    "AA:BB:CC:DD:EE:FF",
    "11:22:33:44:55:66",
    "00:11:22:33:44:55",
    "12:34:56:78:90:AB",
    "01:02:03:04:05:06",
}


def validate_address(address, identity=""):
    for value in (address, identity or address):
        require(ADDRESS.fullmatch(value))
        require(value.upper() not in PLACEHOLDERS, "wrong_scale")


def candidates(infos):
    """Combine duplicate scanners, keeping conflicting identities visibly ambiguous."""

    def rank(candidate):
        age = candidate["age"]
        return (age if age is not None else float("inf"), -candidate["rssi"])

    now = time.monotonic()
    seen = {}
    for info in infos:
        address = info.address.upper()
        if not ADDRESS.fullmatch(address) or address in PLACEHOLDERS:
            continue
        for uuid in info.service_uuids:
            match = SERVICE.fullmatch(uuid)
            if not match:
                continue
            suffix = match[1].upper()
            identity = (
                ":".join(suffix[i : i + 2] for i in range(0, 12, 2))
                if int(suffix, 16)
                else None
            )
            age = (
                max(0, int(now - info.time))
                if getattr(info, "time", None) is not None
                else None
            )
            row = {
                "address": address,
                "identity": identity,
                "rssi": info.rssi,
                "age": age,
            }
            if identity in PLACEHOLDERS:
                row["conflict"] = True
            if address in seen:
                old = seen[address]
                # Never borrow a recent timestamp from a pairing-only beacon.
                if bool(old["identity"]) != bool(identity):
                    if old["identity"]:
                        continue
                else:
                    if old["identity"] != identity or old.get("conflict"):
                        row["conflict"] = True
                    if rank(old) < rank(row):
                        row.update(rssi=old["rssi"], age=old["age"])
            seen[address] = row
    return sorted(seen.values(), key=rank)


async def read_scale_status(bridge):
    """Only ask a compatible proxy for cached metadata, never initiate a connection."""
    if not bridge or bridge.compatibility != "compatible" or not bridge.info:
        return None
    if tuple(map(int, bridge.info["version"].split("."))) < (0, 13, 0):
        return None
    try:
        report = await bridge.call("scale_status")
    except Invalid:
        return {"error": "offline"}
    if report is None:
        return {"error": "unsupported"}
    fields = report.split("|")
    if len(fields) == 5:
        version, bond, firmware, installation, pair = fields
        if (
            version == "1"
            and bond in ("unknown", "saved", "missing")
            and re.fullmatch(r"[0-9]{1,10}", firmware)
            and int(firmware) <= 0xFFFFFFFF
            and installation in ("installed", "factory", "unknown")
            and pair
            in (
                "idle",
                "pairing",
                "pin",
                "verifying",
                "paired",
                "pair_failed",
                "pair_cancelled",
            )
            and (int(firmware) or installation == "unknown")
        ):
            return {
                "bond": bond,
                "firmware": int(firmware) or None,
                "installation": installation,
                "pair": pair,
            }
    return {"error": "invalid"}


def verify_reading(runtime, msg, connection):
    """Observe the normal history consumer. Never pull, ACK or start a BLE operation here."""
    history = runtime["history"]
    bridge = history.bridge
    profiles = {p["id"]: p["name"] for p in bridge.data["base"]["profiles"]}
    now = time.monotonic()
    if msg["action"] == "verify_start":
        require(
            profiles and history.routes and bridge.compatibility == "compatible",
            "proxy",
        )
        check = {
            "owner": id(connection),
            "token": uuid4().hex,
            "node": bridge.data["node"],
            "since": int(time.time()),
            "start": now,
        }
        runtime["reading_check"] = check
        return {"state": "waiting", "token": check["token"]}
    check = runtime.get("reading_check")
    require(
        check
        and check["owner"] == id(connection)
        and check["token"] == msg.get("token")
        and check["node"] == bridge.data["node"],
        "stale",
    )
    start, since = check["start"], check["since"]
    matches = []
    for profile, (at, received) in history.receipts.items():
        if not (start < received <= start + 300 and since < at <= since + 300):
            continue
        member = history.data.get(profile, {})
        if (
            str(at) not in member.get("rows", {})
            or at in member.get("excluded", ())
            or str(at) in member.get("moves", {})
        ):
            continue
        if profile in profiles:
            matches.append({"name": profiles[profile], "at": at})
    if matches:
        runtime.pop("reading_check")
        return {"state": "received", "readings": matches}
    if now - start >= 300:
        runtime.pop("reading_check")
        return {"state": "expired"}
    at, received = history.receipts.get(GUEST, (0, 0))
    if received > start and at > since:
        return {"state": "guest"}
    return {"state": "waiting", "problem": history.problem}
