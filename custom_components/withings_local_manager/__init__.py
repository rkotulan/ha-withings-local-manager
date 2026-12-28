"""Admin-only local manager for Withings Body Smart profile plans."""

import asyncio
from datetime import timedelta
from pathlib import Path

import voluptuous as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store

from .bridge import initialize
from .const import DOMAIN, PANEL
from .history import History, ws_history
from .key_transfer import key_status, ws_association
from .library import ws_profiles, ws_records
from .model import Invalid, check_state, initial, transition
from .onboarding import ws_setup

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PATH = f"/{DOMAIN}/panel.js"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register static application code and the endpoint once per HA process."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(PATH, str(Path(__file__).with_name("panel.js")), False)]
    )
    websocket_api.async_register_command(hass, ws_manager)
    websocket_api.async_register_command(hass, ws_device)
    websocket_api.async_register_command(hass, ws_association)
    websocket_api.async_register_command(hass, ws_history)
    websocket_api.async_register_command(hass, ws_records)
    websocket_api.async_register_command(hass, ws_profiles)
    websocket_api.async_register_command(hass, ws_setup)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Load private plans and register the admin panel."""
    store = Store(hass, 1, DOMAIN, private=True, atomic_writes=True)
    state = await store.async_load()
    if state is None:
        state = initial()
    check_state(state)
    bridge = await initialize(hass, store, state)
    history = History(hass, bridge) if bridge else None
    if history:
        await history.load(hass)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL,
        webcomponent_name=PANEL,
        sidebar_title="Withings Local",
        sidebar_icon="mdi:scale-bathroom",
        module_url=PATH + "?v=0.15.0",
        require_admin=True,
        config_panel_domain=DOMAIN,
    )
    runtime = hass.data[DOMAIN] = {
        "store": store,
        "entry": entry,
        "state": state,
        "lock": asyncio.Lock(),
        "bridge": bridge,
        "history": history,
    }
    if bridge:

        def new_roster():
            history.routes = None
            history.notify()

        bridge.changed = new_roster
        if entry is not None:
            await hass.config_entries.async_forward_entry_setups(entry, ["sensor"])

        async def collect(_now):
            if hass.data.get(DOMAIN) is runtime and not history.lock.locked():
                async with history.lock:
                    if history.closed:
                        return
                    await history.sync_members()
                await history.refresh()

        runtime["stop_history"] = async_track_time_interval(
            hass, collect, timedelta(seconds=20)
        )
        if entry is not None:
            entry.async_create_background_task(
                hass, collect(None), "Withings initial history sync"
            )

        async def refresh(_now):
            if not bridge.monitoring or runtime["lock"].locked():
                return
            async with runtime["lock"]:
                if hass.data.get(DOMAIN) is not runtime:
                    return
                try:
                    await bridge.refresh()
                except (Invalid, OSError, HomeAssistantError):
                    # Preserve the snapshot while ESPHome or storage is offline.
                    return

        runtime["unsubscribe"] = async_track_time_interval(
            hass, refresh, timedelta(seconds=20)
        )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the UI but preserve backups across removal and reinstallation."""
    runtime = hass.data[DOMAIN]
    if (
        entry is not None
        and runtime["bridge"]
        and not await hass.config_entries.async_unload_platforms(entry, ["sensor"])
    ):
        return False
    async with runtime["lock"]:
        if "unsubscribe" in runtime:
            runtime["unsubscribe"]()
            runtime["stop_history"]()
            async with runtime["history"].lock:
                runtime["history"].closed = True
        runtime.pop("key_offer", None)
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
        vol.Optional("watch"): bool,
        vol.Optional("include_scale_backup"): bool,
        vol.Optional("sync"): bool,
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
        bridge = runtime["bridge"]
        queue = False
        if msg["action"] != "get":
            try:
                new = transition(
                    current, msg, scale_backup=bridge.scale_backup if bridge else None
                )
                if msg.get("sync"):
                    if not bridge or msg["action"] not in ("add", "edit"):
                        raise Invalid("disabled")
                    queue = await bridge.prepare_save(current, new, msg)
                if new is not current:
                    if msg.get("sync"):
                        new.pop("review_required", None)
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
        result = {**runtime["state"], "linked": bridge is not None}
        if bridge and (msg.get("watch") or msg.get("sync")):
            # A transport failure after a successful HA save is not a failed
            # add. Return the new revision so retries cannot duplicate a member.
            try:
                if queue:
                    await bridge.queue_save(runtime["state"])
                result["sync"] = await bridge.profile_status(runtime["state"])
            except (Invalid, OSError, HomeAssistantError):
                result["sync"] = {"status": "unverified" if queue else "offline"}
        if (
            bridge
            and msg.get("include_scale_backup")
            and (backup := bridge.scale_backup)
        ):
            result["backups"] = [backup, *result["backups"]]
        connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/device",
        vol.Required("action"): vol.In(
            (
                "status",
                "pair",
                "pin",
                "stop_pair",
                "preview",
                "send",
                "cancel",
                "diagnostics",
            )
        ),
        vol.Optional("revision"): str,
        vol.Optional("target"): str,
        vol.Optional("pin"): str,
        vol.Optional("confirmed"): bool,
        vol.Optional("confirm_removal"): bool,
        vol.Optional("confirm_recovery"): bool,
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
    if msg["action"] == "diagnostics":
        # Read-only and independent of preview tokens, pairing and writes.
        connection.send_result(msg["id"], await runtime["history"].diagnostics())
        return
    async with runtime["lock"]:
        try:
            if hass.data.get(DOMAIN) is not runtime:
                raise Invalid("offline")
            view = await runtime["bridge"].handle(runtime["state"], msg)
            if msg["action"] == "status":
                view["key_source"] = await key_status(runtime["bridge"])
        except Invalid as err:
            connection.send_error(msg["id"], str(err), "Device operation rejected")
            return
        except (OSError, HomeAssistantError):
            connection.send_error(msg["id"], "storage", "Storage unavailable")
            return
        connection.send_result(msg["id"], view)
