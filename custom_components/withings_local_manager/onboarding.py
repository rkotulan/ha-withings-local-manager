"""Administrator setup and separate, explicit WBS13 installation inspection."""

import re
import time
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from .bridge import ADDRESS, Bridge, link_data, persist
from .const import DOMAIN, SCALE_MODELS
from .enrollment import enroll
from .history import decode_diagnostics, identities
from .detection import active_profiles
from .model import Invalid, require, snapshot, validate_profiles
from .node_package import proxy_package
from .records import projected
from .roster import encode
from .scales import selected, suffix
from .wizard import candidates, proxy_candidates, read_scale_status, validate_address, verify_reading

ROSTER = "withings-local-roster/1"
LOCAL = "withings-local-mapping/1"
NODE = re.compile(r"[a-z0-9][a-z0-9-]{0,29}[a-z0-9]")


def nearby_scales(hass):
    if "bluetooth" in hass.config.components:
        try:
            from homeassistant.components.bluetooth import async_discovered_service_info

            return candidates(async_discovered_service_info(hass, connectable=False))
        except (ImportError, KeyError, RuntimeError, HomeAssistantError):
            pass
    return None


async def discover_proxy(hass, runtime, msg):
    """Listen on exactly one encrypted node, including before binding a scale."""
    node = msg.get("node", "")
    require(NODE.fullmatch(node), "proxy")
    bridge = runtime["bridge"]
    if bridge:
        require(node == bridge.data["node"] and "access" not in msg, "proxy")
    else:
        access = msg.get("access", "")
        require(re.fullmatch(r"[a-f0-9]{64}", access), "proxy")
        bridge = Bridge(hass, None, {"node": node, "access": access})
    radio = bridge.primary or bridge
    payload = await radio.call("nearby", "start" if msg.get("start") else "")
    return proxy_candidates(node, payload)


async def add_second(hass, runtime, msg):
    """Only add a fresh, distinct observation from this installation's radio."""
    primary = runtime["bridge"]
    require(primary and not primary.primary and not runtime.get("second"), "disabled")
    require(msg.get("revision") == runtime["state"]["revision"], "stale")
    require(msg.get("confirmed") is True and "access" not in msg, "invalid")
    require(not primary.data["pending"] and not primary.data.get("screens_unconfirmed"), "pending")
    await primary.check_version()
    require(primary.info and primary.info["identity"] and await primary.call("slots") == "2",
            "incompatible")
    address, identity = msg["address"].upper(), msg["identity"].upper()
    validate_address(address, identity)
    require(identity and not {address, identity}.intersection(
        (primary.info["address"], primary.info["identity"])), "wrong_scale")
    seen = await discover_proxy(hass, runtime, {"node": msg["node"]})
    require(any(
        d["address"] == address and d["identity"] == identity and not d.get("conflict")
        for d in seen
    ), "stale")
    store = Store(hass, 1, DOMAIN + ".second.bridge", private=True, atomic_writes=True)
    require(await store.async_load() is None, "stale")
    data = {
        "node": primary.data["node"], "secondary": True,
        "base": {"profiles": [], "users": []}, "archive": {}, "pending": None,
        "previous": None, "last": "seed", "local_only": True, "native_sensors": True,
        "scale_address": address, "scale_identity": identity,
    }
    archived = await archived_link(hass, data).async_load()
    if archived:
        require(archived["scale_address"] == address and archived["scale_identity"] == identity,
                "wrong_scale")
        data = dict(archived, node=primary.data["node"])
    bridge = Bridge(hass, store, data, primary=primary)
    await probe(bridge, replacement=True)
    await persist(store, data)
    return identity


def archived_link(hass, data):
    return Store(hass, 1, DOMAIN + suffix(data) + ".detached", private=True, atomic_writes=True)


def idle_link(runtime):
    confirmed_base(runtime)
    require(not runtime.get("retired") and not runtime["history"].closed, "offline")
    require("first_sample" not in runtime["bridge"].data and
            runtime.get("enrollment", {}).get("expires", 0) <= time.monotonic(), "pending")


def complete_roster(runtime, doc):
    """Keep local entity IDs when a full backup replaces learned mappings."""
    data = runtime["bridge"].data
    require(data.get("local_only") and doc.get("format") == ROSTER, "roster")
    base, archive = roster(deepcopy(doc))
    # A two-field mapping relabelled as a backup cannot restore device settings.
    for u in [*base["users"], *(u for _, u in archive.values())]:
        require({"id", "sn", "fn", "ht", "wt", "sx", "bd"} <= u.keys(), "roster")
        require(isinstance(u["fn"], str) and u["fn"].strip() and
                type(u["sx"]) is int and u["sx"] in (0, 1) and type(u["bd"]) is int and
                all(type(u[k]) in (int, float) and u[k] > 0 for k in ("ht", "wt")), "roster")
    previous = {u["id"]: p for p, u in zip(
        data["base"]["profiles"], data["base"]["users"], strict=True)}
    detection = runtime["history"].detection
    readers = detection.extra()
    if doc.get("identity") or doc.get("address"):
        require(doc.get("identity", "").upper() == data["scale_identity"] and
                doc.get("address", "").upper() == data["scale_address"], "wrong_scale")
    else:
        # Legacy exports without addresses need independent evidence for every ID.
        require(not readers and set(previous) == {u["id"] for u in base["users"]}, "wrong_scale")
    # Detected users live outside the confirmed base. Their generated
    # initials are local labels. Only the matching scale and device user ID
    # identify them. Never split a many-to-one alias into different people.
    require(len(readers) == len(detection.readers()), "roster")
    for uid in readers:
        require("first" not in detection.data["links"][str(uid)], "pending")
    for p, user in zip(base["profiles"], base["users"], strict=True):
        old = previous.pop(user["id"], None)
        if old:
            require(old["initials"] == user["sn"], "wrong_scale")
            p["id"] = old["id"]
        elif user["id"] in readers:
            p["id"] = readers.pop(user["id"])["id"]
    require(not previous and not readers, "roster")
    roster({"format": ROSTER, "base": base, "archive": archive})
    return base, archive


async def change_second(hass, runtime, msg):
    bridge, state = runtime["bridge"], runtime["state"]
    require(bridge and bridge.primary and msg.get("confirmed") is True, "invalid")
    require(msg.get("revision") == state["revision"], "stale")
    idle_link(runtime)
    data = bridge.data
    require(msg.get("identity") == data["scale_identity"] and
            msg.get("address") == data["scale_address"], "wrong_scale")
    await probe(bridge, replacement=True)
    if msg["action"] == "unlink_second":
        # Never erase credentials, pairing or the historical stores. The ESP
        # checks queue and radio state again at the actual point of release.
        await persist(archived_link(hass, data), data)
        require(await bridge.call("unlink") == "ok", "busy_proxy")
        await bridge.store.async_remove()
        require(await bridge.store.async_load() is None, "storage")
    else:
        base, archive = complete_roster(runtime, msg["document"])
        require(await bridge.call("rights") in ("profiles", "screens"), "disabled")
        updated = deepcopy(state)
        if updated["profiles"]:
            snapshot(updated, "auto")
        updated.update(profiles=base["profiles"], revision=uuid4().hex)
        updated.pop("review_required", None)
        updated.pop("prepared", None)
        # Install the draft on reload. An interrupted save can be replayed.
        await bridge.commit(dict(data, local_only=False, managed_roster=True,
                                 base=base, archive=archive, import_state=updated))
    bridge.detached = True
    runtime["retired"] = runtime["history"].closed = True
    runtime["history"].detection.update_notice(closing=True)
    return True


def latest_readings(history):
    if not history:
        return []
    latest = []
    for p in active_profiles(history):
        rows, blocked = projected(history.data, p["id"])
        at = max((int(key) for key in rows if int(key) not in blocked), default=None)
        if at is not None:
            latest.append({"id": p["id"], "name": p["name"], "at": at})
    return latest


def scan(hass, runtime):
    nodes = set()
    for entry in hass.config_entries.async_loaded_entries("esphome"):
        node = entry.runtime_data
        if (
            node.available
            and entry.data.get("noise_psk")
            and any(s.name == "wlm_control" for s in node.services.values())
        ):
            nodes.add(node.device_info.name)
    nearby = nearby_scales(hass)
    bridge = runtime["bridge"]
    return {
        "nodes": sorted(nodes),
        "compatibility": bridge.compatibility if bridge else None,
        "model": SCALE_MODELS.get((bridge.info or {}).get("model")) if bridge else None,
        "firmware": (bridge.info or {}).get("version") if bridge else None,
        "address": (
            bridge.data.get("scale_address") or (bridge.info or {}).get("address")
        )
        if bridge
        else None,
        "identity": (
            bridge.data.get("scale_identity") or (bridge.info or {}).get("identity")
        )
        if bridge
        else None,
        "legacy_sensors": bool(runtime.get("history") and runtime["history"].legacy),
        "nearby": nearby,
        "linked": bridge.data["node"] if bridge else None,
        "managed_second": bool(runtime.get("second") and
                               runtime["second"]["bridge"].data.get("managed_roster")),
        "local_only": bool(bridge and bridge.data.get("local_only")),
        "first_backup": bool(bridge and bridge.data.get("first_roster")),
        "mapped": [p["id"] for p in bridge.data["base"]["profiles"]] if bridge else [],
        "readers": bool(runtime.get("history") and active_profiles(runtime["history"])),
        "verified": latest_readings(runtime.get("history")),
        "pending": bool(
            bridge
            and (bridge.data["pending"] or bridge.data.get("screens_unconfirmed"))
        ),
    }


def roster(doc):
    require(doc.get("format") in (ROSTER, LOCAL), "roster")
    base = doc["base"]
    require(
        set(base) == {"profiles", "users"} and isinstance(base["users"], list), "roster"
    )
    encode(base, True)
    archive = doc.get("archive", {})
    if doc["format"] == LOCAL:
        require(
            not archive
            and ADDRESS.fullmatch(doc["address"])
            and all(set(u) == {"id", "sn"} for u in base["users"]),
            "roster",
        )
    require(isinstance(archive, dict), "roster")
    known = {p["id"] for p in base["profiles"]}
    for key, pair in archive.items():
        p, u = pair
        require(
            key == p["id"] and key not in known and p["initials"] == u["sn"], "roster"
        )
        encode({"profiles": [p], "users": [u]}, True)
    require(
        all(
            p["initials"] == u["sn"]
            for p, u in zip(base["profiles"], base["users"], strict=True)
        ),
        "roster",
    )
    identities({"base": base, "archive": archive})
    return base, archive


def template(
    base,
    address,
    pairing,
    identity="",
    writes="none",
    node="body-smart-lab",
    flash=False,
    source="github",
    managed_key=False,
    address_from_ha=False,
    provision_key=False,
):
    """Generate an independent lab node. Keep all secrets in ESPHome."""
    require(NODE.fullmatch(node))
    if not address_from_ha or address or identity:
        validate_address(address, identity)
    require(writes in ("none", "screens", "profiles") and source in ("github", "local"))
    text = Path(__file__).with_name("node.txt").read_text(encoding="utf-8")
    if source == "local":
        text = (
            text[: text.index("      type: git")]
            + "      type: local\n      path: components\n"
            + text[text.index("    components: [") :]
        )
    text = text.replace("name: body-smart-lab", f'name: "{node}"')
    if address_from_ha:
        require(managed_key and base is not None, "invalid")
        address = "00:00:00:00:00:00"
        identity = ""
        text = text.replace("  id: scale\n", "  id: scale\n  address_from_ha: true\n")
    text = text.replace("!secret scale_ble_address", '"' + address.upper() + '"')
    if base is None:
        require(not pairing and writes == "none" and not flash and not identity)
        return (
            text[: text.index("\nbody_smart:")]
            + """
body_smart:
  ble_client_id: scale_link
  manager_id: wlm
  inspect_only: true
  status: { name: "Installation check" }
"""
        )
    if managed_key:
        text = text.replace(
            "association_key: !secret scale_association_key", "allow_key_update: true"
        )
    if flash:
        text = text.replace("persist_history: false", "persist_history: true")
    if writes != "none":
        text = text.replace("allow_screens: false", "allow_screens: true")
    if writes == "profiles":
        text = text.replace("allow_settings: false", "allow_settings: true")
    if pairing:
        text = text.replace("allow_pairing: false", "allow_pairing: true")
    if provision_key:
        # Own-key provisioning of a factory unit: minted in HA, delivered via
        # key_save, written by the proxy. Needs managed key storage and pairing,
        # a known address and real members; never the managed-roster path.
        require(managed_key and pairing and not address_from_ha and base["users"], "invalid")
        text = text.replace(
            "  manager_id: wlm\n", "  manager_id: wlm\n  provision_key: true\n"
        )
    if identity:
        require(ADDRESS.fullmatch(identity))
        text = text.replace(
            "  members:", f'  device_address: "{identity.upper()}"\n  members:'
        )
    if not base["users"]:
        require(writes == "none" and not flash)
        text = text.replace("  members:", "  learn_members: true")
        for key in ("wlm_access", "api_encryption_key", "scale_association_key"):
            text = text.replace(
                f"!secret {key}", f"!secret {node.replace('-', '_')}_{key}"
            )
        return text
    if address_from_ha:
        # A managed proxy receives its confirmed member map from HA.
        return text.replace("  members:", "  managed_members: true")
    for i, user in enumerate(base["users"], 1):
        text += f"    - user_id: {user['id']}\n"
        # HA owns the entities. Internal sensors select fields for the ledger.
        for key in (
            "weight",
            "fat_mass",
            "muscle_mass",
            "bone_mass",
            "water",
            "heart_rate",
            "visceral_fat",
            "bmr",
            "metabolic_age",
        ):
            text += f"      {key}: {{ id: member_{i}_{key}, internal: true }}\n"
    return text


async def inspect_scale(hass, runtime, msg):
    """Use a temporary encrypted connection. Never link the lab node or store its credentials."""
    action = msg["action"]
    address = msg.get("address", "").upper()
    require(
        ADDRESS.fullmatch(address)
        and address not in ("00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF")
    )
    node = msg.get("node", "")
    require(NODE.fullmatch(node), "proxy")
    if runtime["bridge"]:
        bridge = runtime["bridge"]
        data = bridge.data
        known = {
            value.upper()
            for value in (
                data.get("scale_address"),
                data.get("scale_identity"),
                (bridge.info or {}).get("address"),
                (bridge.info or {}).get("identity"),
            )
            if value
        }
        require(known and node != data["node"] and address not in known, "wrong_scale")
    if action == "inspect_yaml":
        return await hass.async_add_executor_job(
            template, None, address, False, "", "none", node, False, "github"
        )
    require(re.fullmatch("[a-f0-9]{64}", msg.get("access", "")), "proxy")
    if action == "inspect_start":
        require(msg.get("confirmed") is True)
    pin = msg.get("pin", "")
    require(
        re.fullmatch("[0-9]{6}", pin) if action == "inspect_pin" else not pin, "pin"
    )
    temporary = Bridge(hass, None, {"node": node, "access": msg["access"]})
    result = await temporary.call(action, address, pin)
    require(
        result[:2] == ["", "idle"]
        and result[2]
        in (
            "idle",
            "pairing",
            "pin",
            "verifying",
            "pair_failed",
            "pair_cancelled",
            "installed",
            "factory",
            "unsupported_fw",
            "unknown_state",
            "association_required",
        ),
        "proxy",
    )
    return result[2]


def confirmed_base(runtime):
    bridge = runtime.get("bridge")
    require(bridge, "offline")
    link = bridge.data
    require(not link["pending"] and not link.get("screens_unconfirmed"), "pending")
    return link["base"]


async def probe(bridge, *, replacement=False, current=False):
    status, pair, writes, _ = await bridge.permissions()
    require(
        status[1]
        in ("idle", "ack", "cancelled", "stopped", "expired", "refused", "rejected")
        and status[2] not in ("pairing", "pin", "verifying"),
        "pending",
    )
    if bridge.info:
        info = bridge.info
        require(info["history"], "disabled")
        if bridge.data.get("local_only"):
            require(not info["users"] and writes == "none", "incompatible")
        elif not bridge.primary and not current and not info.get("managed") and not (
            bridge.data.get("managed_roster") and not info["users"]
        ):
            require(
                info["users"] == sorted(u["id"] for u in bridge.data["base"]["users"]),
                "roster",
            )
        bridge.data.update(
            scale_address=info["address"], scale_identity=info["identity"]
        )
    elif replacement:
        raise Invalid("incompatible")
    if replacement:
        stats = decode_diagnostics(await bridge.call("diagnostics"))
        require(
            stats["phase"] in ("idle", "complete", "failed")
            and not stats["queued"]
            and stats["storage"] in ("ram", "flash"),
            "busy_proxy",
        )
    page = await bridge.call("history")
    require(page is not None, "disabled")
    if replacement:
        require(page == "[]", "busy_proxy")
    return {
        "node": bridge.data["node"],
        "pair": pair,
        "writes": writes,
        "firmware": (bridge.info or {}).get("version"),
    }


async def replacement(hass, runtime, msg, connection):
    """Only switch the HA binding. No BLE command, bond deletion or queue ACK."""
    old = runtime["bridge"]
    base = confirmed_base(runtime)
    second = runtime.get("second")
    if second:
        idle_link(runtime)
        idle_link(second)
        peer = second["bridge"]
        require(msg.get("identity") == peer.data["scale_identity"], "disabled")
    else:
        require(not msg.get("identity"), "stale")
    require(msg.get("revision") == runtime["state"]["revision"], "stale")
    node = msg.get("node", "")
    require(NODE.fullmatch(node) and node != old.data["node"], "proxy")
    require(re.fullmatch("[a-f0-9]{64}", msg.get("access", "")), "proxy")
    address = msg.get("address", "").upper()
    require(ADDRESS.fullmatch(address), "wrong_scale")
    require(
        not old.data.get("scale_address") or old.data["scale_address"] == address,
        "wrong_scale",
    )
    if old.info:
        require(old.info["address"] == address, "wrong_scale")
    candidate = deepcopy(old.data)
    candidate.update(
        node=node, access=msg["access"], scale_address=address, native_sensors=True
    )
    if old.info:
        candidate["scale_identity"] = old.info["identity"]
    other = Bridge(hass, old.store, candidate)
    summary = await probe(other, replacement=True)
    summary.update(
        address=address, profiles=len(base["profiles"]), identity=other.info["identity"]
    )
    if second:
        require(await other.call("slots") == "2", "incompatible")
        # The second bridge borrows node access from the primary. Do not copy
        # the password into a second store or switch either live target here.
        next_peer = Bridge(hass, peer.store, dict(deepcopy(peer.data), node=node), primary=other)
        detail = await probe(next_peer, replacement=True)
        detail.update(identity=peer.data["scale_identity"], address=peer.data["scale_address"],
                      profiles=len(peer.data["base"]["profiles"]),
                      revision=second["state"]["revision"])
        summary["second"] = detail
        candidate["shared_target"] = [detail["address"], detail["identity"]]
        base = [base, peer.data["base"], peer.data.get("local_only")]
    if msg["action"] == "preview_proxy":
        if second:
            require(old.data["node"] in scan(hass, runtime)["nodes"], "offline")
            await probe(old, replacement=True, current=True)
            await probe(peer, replacement=True)
        elif old.data["node"] in scan(hass, runtime)["nodes"]:
            previous = await old.call("diagnostics")
            if previous is not None:
                report = decode_diagnostics(previous)
                require(
                    report["phase"] in ("idle", "complete", "failed")
                    and not report["queued"],
                    "busy_proxy",
                )
        token = uuid4().hex
        # Bind to this connection without retaining the supplied password.
        runtime["switch"] = (
            id(connection),
            token,
            time.monotonic() + 120,
            summary,
            deepcopy(base),
        )
        return {**summary, "token": token}
    pending = runtime.pop("switch", None)
    require(
        pending
        and pending[0] == id(connection)
        and msg.get("token") == pending[1]
        and time.monotonic() < pending[2]
        and summary == pending[3]
        and base == pending[4],
        "stale",
    )
    require(msg.get("confirmed") is True and msg.get("disconnected") is True, "invalid")
    require(
        not any(
            e.runtime_data.available
            and getattr(e.runtime_data.device_info, "name", None) == old.data["node"]
            for e in hass.config_entries.async_loaded_entries("esphome")
        ),
        "old_online",
    )
    backup = Store(
        hass, 1, DOMAIN + ".previous_bridge", private=True, atomic_writes=True
    )
    await persist(backup, old.data)
    await old.commit(candidate)
    if second:
        peer.data["node"] = node
        peer.preview = None
        peer.info = next_peer.info
        peer.compatibility = "compatible"
        second["history"].routes = None
    old.preview = None
    old.info = other.info
    old.compatibility = "compatible"
    runtime["history"].routes = None
    return True


async def connect(hass, runtime, msg):
    require(not runtime["bridge"] and msg.get("confirmed") is True, "stale")
    state = runtime["state"]
    require(msg.get("revision") == state["revision"], "stale")
    doc = msg.get("document")
    if msg.get("address") or msg.get("identity"):
        validate_address(msg.get("address", ""), msg.get("identity", ""))
    if doc is None or doc.get("format") == LOCAL:
        require(msg.get("local_only") is True, "invalid")
        address = msg.get("address", "").upper()
        require(
            ADDRESS.fullmatch(address)
            and address not in ("00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF"),
            "wrong_scale",
        )
        require(
            NODE.fullmatch(msg["node"]) and re.fullmatch("[a-f0-9]{64}", msg["access"]),
            "proxy",
        )
        base = {"profiles": [], "users": []} if doc is None else roster(doc)[0]
        if doc is not None:
            require(doc["address"].upper() == address, "wrong_scale")
            require(
                doc.get("identity", "").upper() == msg.get("identity", "").upper(),
                "wrong_scale",
            )
        data = {
            "node": msg["node"],
            "access": msg["access"],
            "base": base,
            "pending": None,
            "archive": {},
            "previous": None,
            "last": "seed",
            "local_only": True,
            "native_sensors": True,
            "scale_address": address,
            "scale_identity": msg.get("identity", "").upper(),
        }
    else:
        base, archive = roster(doc)
        if doc.get("identity") or doc.get("address"):
            validate_address(doc["address"], doc["identity"])
            require(not msg.get("address") or msg["address"].upper() == doc["address"].upper(),
                    "wrong_scale")
            require(not msg.get("identity") or msg["identity"].upper() == doc["identity"].upper(),
                    "wrong_scale")
            msg = dict(msg, address=doc["address"], identity=doc["identity"])
        data = link_data({"node": msg["node"], "access": msg["access"], "base": base})
        data["archive"] = archive
        if doc.get("takeover") is True:
            require(doc.get("identity") and doc.get("address") and all(
                {"id", "sn", "fn", "ht", "wt", "sx", "bd"} <= u.keys()
                for u in base["users"]), "roster")
            data.update(managed_roster=True, native_sensors=True)
        if msg.get("address"):
            data["scale_address"] = msg["address"].upper()
            data["scale_identity"] = msg.get("identity", "").upper()
    store = Store(hass, 1, DOMAIN + ".bridge", private=True, atomic_writes=True)
    require(await store.async_load() is None, "stale")
    bridge = Bridge(hass, store, data)
    await probe(bridge, replacement=bool(data.get("local_only")))
    if msg.get("address") and bridge.info:
        require(data.get("scale_address") == msg["address"].upper(), "wrong_scale")
    if msg.get("identity"):
        require(
            bridge.info and bridge.info["identity"] == msg["identity"].upper(),
            "wrong_scale",
        )
    if base["profiles"] and not state["profiles"] and not state["backups"]:
        state = {
            **state,
            "profiles": validate_profiles(base["profiles"]),
            "revision": uuid4().hex,
        }
        await persist(runtime["store"], state)
        runtime["state"] = state
    await persist(store, data)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/setup",
        vol.Optional("scale"): str,
        vol.Optional("include_slots"): bool,
        vol.Required("action"): vol.In(
            (
                "scan",
                "discover",
                "discover_proxy",
                "add_second",
                "manage_second",
                "unlink_second",
                "verify_start",
                "verify_read",
                "export",
                "export_first",
                "connect",
                "yaml",
                "preview_proxy",
                "replace_proxy",
                "inspect_yaml",
                "inspect_start",
                "inspect_pin",
                "inspect_status",
                "inspect_stop",
                "learn_yaml",
                "learn_start",
                "learn_read",
                "learn_confirm",
                "learn_stop",
            )
        ),
        vol.Optional("revision"): str,
        vol.Optional("start"): bool,
        vol.Optional("node"): str,
        vol.Optional("access"): str,
        vol.Optional("pin"): str,
        vol.Optional("address"): str,
        vol.Optional("identity"): str,
        vol.Optional("pairing"): bool,
        vol.Optional("writes"): vol.In(("none", "screens", "profiles")),
        vol.Optional("source"): vol.In(("github", "local")),
        vol.Optional("flash"): bool,
        vol.Optional("managed_key"): bool,
        vol.Optional("address_from_ha"): bool,
        vol.Optional("provision_key"): bool,
        vol.Optional("shared_proxy"): bool,
        vol.Optional("allow_takeover"): bool,
        vol.Optional("token"): str,
        vol.Optional("target"): str,
        vol.Optional("disconnected"): bool,
        vol.Optional("confirmed"): bool,
        vol.Optional("local_only"): bool,
        vol.Optional("document"): dict,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_setup(hass, connection, msg):
    runtime = selected(hass, msg)
    try:
        require(runtime, "offline")
        async with runtime["lock"]:
            require(selected(hass, msg) is runtime, "offline")
            action = msg["action"]
            if "scale" in msg:
                require(action in (
                    "scan", "discover_proxy", "discover", "verify_start", "verify_read",
                    "learn_start", "learn_read", "learn_confirm", "learn_stop", "export", "export_first",
                    "manage_second", "unlink_second",
                ), "disabled")
            if action == "scan":
                if runtime["bridge"]:
                    try:
                        await runtime["bridge"].check_version()
                    except Invalid:
                        # The scan should still show alternatives when the
                        # current proxy is incompatible or no longer reachable.
                        pass
                result = scan(hass, runtime)
                result["scale"] = await read_scale_status(runtime["bridge"])
                bridge = runtime["bridge"]
                if (msg.get("include_slots") and bridge and not bridge.primary
                        and not runtime.get("second") and bridge.info and bridge.info["identity"]):
                    try:
                        result["can_add_second"] = await bridge.call("slots") == "2"
                    except Invalid:
                        result["can_add_second"] = False
            elif action == "add_second":
                result = await add_second(hass, runtime, msg)
            elif action in ("manage_second", "unlink_second"):
                require("scale" in msg and runtime["history"], "disabled")
                async with runtime["history"].lock:
                    result = await change_second(hass, runtime, msg)
            elif action == "discover":
                result = nearby_scales(hass)
            elif action == "discover_proxy":
                result = await discover_proxy(hass, runtime, msg)
            elif action in ("verify_start", "verify_read"):
                history = runtime["history"]
                require(history and not history.closed, "offline")
                async with history.lock:
                    result = verify_reading(runtime, msg, connection)
            elif action.startswith("inspect_"):
                result = await inspect_scale(hass, runtime, msg)
            elif action == "learn_yaml":
                require(
                    not runtime["bridge"] or runtime["bridge"].data.get("local_only"),
                    "disabled",
                )
                if runtime["bridge"]:
                    require(msg["node"] != runtime["bridge"].data["node"], "proxy")
                require(
                    msg["address"].upper()
                    not in ("00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF"),
                    "wrong_scale",
                )
                result = await hass.async_add_executor_job(
                    template,
                    {"users": []},
                    msg["address"],
                    True,
                    msg.get("identity", ""),
                    "none",
                    msg["node"],
                    False,
                    msg.get("source", "github"),
                    msg.get("managed_key", False),
                    msg.get("address_from_ha", False),
                )
                if msg.get("allow_takeover"):
                    require(msg.get("address_from_ha") and msg.get("managed_key"), "invalid")
                    result = result.replace("  learn_members: true", "  learn_members: true\n  allow_takeover: true")
                if msg.get("shared_proxy"):
                    result = proxy_package(result)
            elif action.startswith("learn_"):
                require(runtime["history"], "offline")
                async with runtime["history"].lock:
                    result = await enroll(runtime, msg, connection)
            elif action == "export_first":
                require(runtime["bridge"], "offline")
                data = runtime["bridge"].data
                require(data.get("first_roster") and not data.get("local_only"), "disabled")
                result = dict(format=ROSTER, base=data["first_roster"], archive={},
                              address=data["scale_address"], identity=data["scale_identity"], takeover=True)
                roster(result)
            elif action == "export":
                require(runtime["bridge"], "offline")
                data = runtime["bridge"].data
                require(
                    not data["pending"] and not data.get("screens_unconfirmed"),
                    "pending",
                )
                current = {p["id"] for p in data["base"]["profiles"]}
                result = {
                    "format": ROSTER,
                    "base": data["base"],
                    "archive": {
                        k: v for k, v in data["archive"].items() if k not in current
                    },
                }
                if data.get("local_only"):
                    result.update(
                        format=LOCAL,
                        address=data["scale_address"],
                        identity=data["scale_identity"],
                    )
                elif data.get("scale_identity") and data.get("scale_address"):
                    result.update(address=data["scale_address"], identity=data["scale_identity"])
                    if data.get("managed_roster") and not data.get("secondary"):
                        result["takeover"] = True
                roster(result)
            elif action == "yaml":
                require(
                    not (runtime["bridge"] and runtime["bridge"].data.get("local_only"))
                    and msg.get("document", {}).get("format") != LOCAL,
                    "disabled",
                )
                base = (
                    confirmed_base(runtime)
                    if runtime["bridge"]
                    else roster(msg["document"])[0]
                )
                node = msg.get("node", "body-smart-lab")
                if runtime["bridge"]:
                    require(node != runtime["bridge"].data["node"], "proxy")
                result = await hass.async_add_executor_job(
                    template,
                    base,
                    msg["address"],
                    msg.get("pairing", False),
                    msg.get("identity", ""),
                    msg.get("writes", "none"),
                    node,
                    msg.get("flash", False),
                    msg.get("source", "github"),
                    msg.get("managed_key", False),
                    msg.get("address_from_ha", False),
                    msg.get("provision_key", False),
                )
            elif action in ("preview_proxy", "replace_proxy"):
                require(runtime["history"], "offline")
                async with runtime["history"].lock:
                    if second := runtime.get("second"):
                        async with second["lock"], second["history"].lock:
                            result = await replacement(hass, runtime, msg, connection)
                    else:
                        result = await replacement(hass, runtime, msg, connection)
            else:
                await connect(hass, runtime, msg)
                result = True
        if action in ("connect", "replace_proxy", "add_second", "manage_second", "unlink_second") and runtime["entry"] is not None:
            require(
                await hass.config_entries.async_reload(runtime["entry"].entry_id),
                "offline",
            )
        connection.send_result(msg["id"], result)
    except Invalid as err:
        connection.send_error(msg["id"], str(err), "Setup rejected")
    except (TypeError, KeyError, ValueError, AttributeError, OverflowError):
        connection.send_error(msg["id"], "roster", "Invalid setup")
    except (OSError, HomeAssistantError):
        connection.send_error(msg["id"], "storage", "Storage unavailable")
