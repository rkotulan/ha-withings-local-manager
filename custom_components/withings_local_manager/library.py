"""Permission-filtered card discovery and admin-only measurement management."""

import voluptuous as vol
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .detection import active_profiles
from .model import Invalid, require
from .records import FORMAT, GUEST, move, pulse_status, restore
from .scales import instances, selected


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/profiles"})
@websocket_api.async_response
async def ws_profiles(hass, connection, msg):
    profiles = []
    root = hass.data.get(DOMAIN)
    omitted = set()
    if connection.user and root and (people := root.get("people")):
        for pid, person in people.linked().items():
            fields = {
                k: v for k, v in people.sensors.get(pid, {}).items()
                if connection.user.permissions.check_entity(v, POLICY_READ)
            }
            if "weight" in fields:
                profiles.append({"name": person["fields"]["name"], **fields})
                omitted.update(enumerate(person["profiles"]))
    for index, runtime in enumerate(instances(root)):
        history = runtime.get("history")
        if not history or not connection.user:
            continue
        for p in active_profiles(history):
            if (index, p["id"]) in omitted:
                continue
            fields = history.sensors.get(p["id"], {}).copy()
            for entity, pid in history.legacy.items():
                if pid == p["id"]:
                    fields["weight"] = entity
            allowed = {
                k: v
                for k, v in fields.items()
                if connection.user.permissions.check_entity(v, POLICY_READ)
            }
            if "weight" in allowed:
                name = p["name"]
                if history.bridge.data.get("secondary"):
                    name += " · " + ("Váha 2" if hass.config.language == "cs" else "Scale 2")
                profiles.append({"name": name, **allowed})
    connection.send_result(msg["id"], profiles)


def page(history, source, offset):
    link = history.bridge.data
    active = {p["id"]: p["name"] for p in active_profiles(history)}
    names = {**{k: p["name"] for k, (p, _) in link["archive"].items()}, **active}
    member = history.data.get(source, {})
    keys = sorted(member.get("rows", {}), key=int, reverse=True)
    blocked = set(member.get("excluded", []))
    rows = [
        {
            "at": int(k),
            "kg": member["rows"][k][0],
            "pulse": pulse_status(link, source, member["rows"][k]),
            "excluded": int(k) in blocked,
            "to": member.get("moves", {}).get(k),
        }
        for k in keys[offset : offset + 25]
    ]
    guests = history.data.get(GUEST, {})
    return {
        "revision": history.revision,
        "active": active,
        "names": names,
        "source": source,
        "offset": offset,
        "total": len(keys),
        "rows": rows,
        "guests": len(guests.get("rows", {})) - len(guests.get("moves", {})),
    }


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/records",
        vol.Optional("scale"): str,
        vol.Required("action"): vol.In(("list", "move", "export", "restore")),
        vol.Optional("source", default=GUEST): str,
        vol.Optional("offset", default=0): vol.All(int, vol.Range(min=0)),
        vol.Optional("at"): int,
        vol.Optional("target"): str,
        vol.Optional("revision"): str,
        vol.Optional("confirmed"): bool,
        vol.Optional("document"): dict,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_records(hass, connection, msg):
    runtime = selected(hass, msg)
    if not runtime or not runtime["history"]:
        connection.send_error(msg["id"], "offline", "Manager unavailable")
        return
    history = runtime["history"]
    try:
        async with runtime["lock"], history.lock:
            require(not history.closed, "offline")
            action = msg["action"]
            if action == "export":
                archive = {"format": FORMAT, "data": history.data}
                if history.bridge.data.get("secondary"):
                    archive["scale"] = history.bridge.data["scale_identity"]
                connection.send_result(msg["id"], archive)
                return
            view = page(history, msg["source"], msg["offset"])
            if action != "list":
                require(msg.get("revision") == history.revision, "stale")
                require(msg.get("confirmed") is True)
                count = None
                if action == "move":
                    require("target" in msg)
                    changed = move(
                        history.data,
                        msg["source"],
                        msg.get("at"),
                        msg["target"],
                        view["active"],
                    )
                else:
                    doc = msg.get("document")
                    require(isinstance(doc, dict) and doc.get("scale") == msg.get("scale"),
                            "wrong_scale")
                    changed, count = restore(
                        history.data, doc, set(view["names"])
                    )
                await history.save(changed)
                view = page(history, msg["source"], msg["offset"])
                view["added"] = count
            connection.send_result(msg["id"], view)
    except Invalid as err:
        connection.send_error(msg["id"], str(err), "Change rejected")
    except (TypeError, KeyError, ValueError):
        connection.send_error(msg["id"], "invalid", "Invalid history")
    except (OSError, HomeAssistantError):
        connection.send_error(msg["id"], "storage", "Storage unavailable")
