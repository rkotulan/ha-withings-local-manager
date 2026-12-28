"""Permission-filtered card discovery and admin-only measurement management."""

import voluptuous as vol
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .model import Invalid, require
from .records import FORMAT, GUEST, move, restore


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/profiles"})
@websocket_api.async_response
async def ws_profiles(hass, connection, msg):
    history = hass.data.get(DOMAIN, {}).get("history")
    profiles = []
    if history and connection.user:
        for p in history.bridge.data["base"]["profiles"]:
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
                profiles.append({"name": p["name"], **allowed})
    connection.send_result(msg["id"], profiles)


def page(history, source, offset):
    link = history.bridge.data
    active = {p["id"]: p["name"] for p in link["base"]["profiles"]}
    names = {**{k: p["name"] for k, (p, _) in link["archive"].items()}, **active}
    member = history.data.get(source, {})
    keys = sorted(member.get("rows", {}), key=int, reverse=True)
    blocked = set(member.get("excluded", []))
    rows = [
        {
            "at": int(k),
            "kg": member["rows"][k][0],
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
    runtime = hass.data.get(DOMAIN)
    if not runtime or not runtime["history"]:
        connection.send_error(msg["id"], "offline", "Manager unavailable")
        return
    history = runtime["history"]
    try:
        async with runtime["lock"], history.lock:
            require(not history.closed, "offline")
            action = msg["action"]
            if action == "export":
                connection.send_result(
                    msg["id"], {"format": FORMAT, "data": history.data}
                )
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
                    changed, count = restore(
                        history.data, msg.get("document"), set(view["names"])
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
