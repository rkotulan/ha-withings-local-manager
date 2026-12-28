"""First connection without a device roster. Never synthesize scale settings."""

import json
import time
from copy import deepcopy
from uuid import uuid4

from .history import identities
from .model import require, validate_profiles
from .records import valid_values


async def enroll(runtime, msg, connection):
    """Bind one fresh authenticated measurement to a local profile after review."""
    bridge, history = runtime["bridge"], runtime["history"]
    require(bridge and bridge.data.get("local_only") and not history.closed, "disabled")
    action = msg["action"]
    current = runtime["state"]
    pending = runtime.get("enrollment")
    if action == "learn_start":
        require(current["revision"] == msg.get("revision"), "stale")
        require(not pending or time.monotonic() >= pending["expires"], "pending")
        profile = next(
            (p for p in current["profiles"] if p["id"] == msg.get("target")), None
        )
        require(
            profile and profile["id"] not in identities(bridge.data).values(), "roster"
        )
        require(len(bridge.data["base"]["users"]) < 8, "roster")
        await history.sync_members()
        require(history.routes, "proxy")
        token = uuid4().hex
        now = int(time.time())
        reply = await bridge.call(
            "learn_start", token, f"{now}{int(len(profile['screens']) > 1)}"
        )
        require(reply != "busy", "pending")
        require(reply == "waiting", "proxy")
        runtime["enrollment"] = {
            "token": token,
            "owner": id(connection),
            "since": now,
            "expires": time.monotonic() + 300,
            "revision": current["revision"],
            "profile": profile,
        }
        return {"state": "waiting", "token": token}
    require(
        pending
        and pending["token"] == msg.get("token")
        and pending["owner"] == id(connection),
        "stale",
    )
    token = pending["token"]
    if time.monotonic() >= pending["expires"]:
        runtime.pop("enrollment")
        return {"state": "expired"}
    await bridge.check_version()
    if action == "learn_stop" or current["revision"] != pending["revision"]:
        await bridge.call("learn_stop", token)
        runtime.pop("enrollment")
        return {"state": "stopped"}
    reply = await bridge.call("learn_read", token)
    if reply in ("guest", "known", "multiple", "expired"):
        if reply != "expired":
            await bridge.call("learn_stop", token)
        runtime.pop("enrollment")
        return {"state": reply}
    if reply == "waiting":
        return {"state": "waiting"}
    require(reply and reply.startswith("[["), "proxy")
    page = json.loads(reply)
    require(
        isinstance(page, list) and len(page) == 1 and isinstance(page[0], list), "proxy"
    )
    uid, at, *values = page[0]
    require(
        type(uid) is int
        and 0 < uid < 0xFFFFFFFF
        and uid not in identities(bridge.data),
        "roster",
    )
    require(
        type(at) is int
        and pending["since"] < at <= min(int(time.time()) + 15, pending["since"] + 300),
        "stale",
    )
    valid_values(values)
    profile = pending["profile"]
    if len(profile["screens"]) == 1:
        values[1:] = [None] * (len(values) - 1)
    row = [uid, at, *values]
    if action == "learn_read":
        pending["review"] = row
        return {"state": "review", "at": at, "kg": values[0]}
    require(
        action == "learn_confirm"
        and msg.get("confirmed") is True
        and pending.get("review") == row
        and msg.get("target") == profile["id"],
        "stale",
    )
    data = deepcopy(bridge.data)
    base = data["base"]
    base["profiles"] = validate_profiles([*base["profiles"], profile])
    base["users"].append({"id": uid, "sn": profile["initials"]})
    # Store the mapping and its first sample atomically. Resume the merge on
    # the next history tick if HA is interrupted between the two stores.
    data["first_sample"] = row
    await bridge.commit(data)
    runtime.pop("enrollment")
    await history.sync_members()
    require("first_sample" not in bridge.data, "storage")
    return {"state": "saved", "at": at}
