"""Admin-only local manager for Withings Body Smart profile plans."""

import asyncio
from pathlib import Path

import voluptuous as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store

from .bridge import initialize
from .const import DOMAIN, PANEL
from .model import Invalid, check_state, initial, transition

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PATH = f"/{DOMAIN}/panel.js"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register static application code and the endpoint once per HA process."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(PATH, str(Path(__file__).with_name("panel.js")), False)]
    )
    websocket_api.async_register_command(hass, ws_manager)
    websocket_api.async_register_command(hass, ws_device)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Load private plans and register the admin panel."""
    store = Store(hass, 1, DOMAIN, private=True, atomic_writes=True)
    state = await store.async_load()
    if state is None:
        state = initial()
    check_state(state)
    bridge = await initialize(hass, store, state)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL,
        webcomponent_name=PANEL,
        sidebar_title="Withings Local",
        sidebar_icon="mdi:scale-bathroom",
        module_url=PATH + "?v=0.2.0",
        require_admin=True,
        config_panel_domain=DOMAIN,
    )
    hass.data[DOMAIN] = {
        "store": store,
        "state": state,
        "lock": asyncio.Lock(),
        "bridge": bridge,
    }
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the UI but preserve backups across removal and reinstallation."""
    runtime = hass.data[DOMAIN]
    async with runtime["lock"]:
        frontend.async_remove_panel(hass, PANEL)
        hass.data.pop(DOMAIN)
    return True


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/manage",
        vol.Required("action"): vol.In(
            (
                "get",
                "add",
                "edit",
                "delete",
                "backup",
                "restore",
                "delete_backup",
                "import",
            )
        ),
        vol.Optional("revision"): str,
        vol.Optional("target"): str,
        vol.Optional("data"): dict,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_manager(hass, connection, msg):
    """Serialize revisions from different browser sessions."""
    runtime = hass.data.get(DOMAIN)
    if runtime is None:
        connection.send_error(msg["id"], "offline", "Manager is unavailable")
        return
    async with runtime["lock"]:
        if hass.data.get(DOMAIN) is not runtime:
            connection.send_error(msg["id"], "offline", "Manager was unloaded")
            return
        current = runtime["state"]
        if msg["action"] != "get":
            try:
                new = transition(current, msg)
                if new is not current:
                    store = runtime["store"]
                    await store.async_save(new)
                    # HA Store can log a write failure without raising it.
                    if await store.async_load() != new:
                        raise HomeAssistantError("Write not verified")
                    runtime["state"] = new
            except Invalid as err:
                connection.send_error(msg["id"], str(err), "Profile change rejected")
                return
            except (OSError, HomeAssistantError):
                connection.send_error(msg["id"], "storage", "Storage error")
                return
        connection.send_result(
            msg["id"], {**runtime["state"], "linked": runtime["bridge"] is not None}
        )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/device",
        vol.Required("action"): vol.In(
            ("status", "pair", "pin", "preview", "send", "cancel")
        ),
        vol.Optional("revision"): str,
        vol.Optional("target"): str,
        vol.Optional("pin"): str,
        vol.Optional("confirmed"): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_device(hass, connection, msg):
    """Only administrators can inspect and confirm a scale transaction."""
    runtime = hass.data.get(DOMAIN)
    if not runtime or not runtime["bridge"]:
        connection.send_error(msg["id"], "proxy", "No bridge configured")
        return
    async with runtime["lock"]:
        try:
            if hass.data.get(DOMAIN) is not runtime:
                raise Invalid("offline")
            view = await runtime["bridge"].handle(runtime["state"], msg)
        except Invalid as err:
            connection.send_error(msg["id"], str(err), "Device operation rejected")
            return
        except (OSError, HomeAssistantError):
            connection.send_error(msg["id"], "storage", "Storage unavailable")
            return
        connection.send_result(msg["id"], view)
