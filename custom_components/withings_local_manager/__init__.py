"""Admin-only local manager for Withings Body Smart profile plans."""

import asyncio
import time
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

from . import android
from .bridge import Bridge, initialize, persist
from .scales import instances, selected, suffix
from .wizard import read_scale_status, validate_address
from .const import DEFAULT_MODEL, DOMAIN, PANEL, SCALE_MODELS
from .history import History, ws_history
from .key_transfer import key_status, ws_association
from .library import ws_profiles, ws_records
from .migration import apply_plan
from .model import Invalid, check_state, initial, require, transition
from .onboarding import ws_setup
from .people import People, ws_people

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PATH = f"/{DOMAIN}/panel.js"
PANEL_URL = PATH + "?v=0.16.0"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register static application code and the endpoint once per HA process."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(PATH, str(Path(__file__).with_name("panel.js")), False),
         StaticPathConfig(f"/{DOMAIN}/android.js", str(Path(__file__).with_name("android.js")), False)]
    )
    websocket_api.async_register_command(hass, ws_manager)
    websocket_api.async_register_command(hass, ws_device)
    websocket_api.async_register_command(hass, ws_association)
    websocket_api.async_register_command(hass, ws_history)
    websocket_api.async_register_command(hass, ws_records)
    websocket_api.async_register_command(hass, ws_profiles)
    websocket_api.async_register_command(hass, ws_people)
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
    if bridge and entry is not None:
        await apply_plan(hass, entry, bridge)
    history = History(hass, bridge) if bridge else None
    if history:
        await history.load(hass)
    second = await _load_second(hass, entry, bridge) if bridge else None
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL,
        webcomponent_name="withings-scale-panel",
        sidebar_title="Withings Local",
        sidebar_icon="mdi:scale-bathroom",
        module_url=PANEL_URL + "&m=40",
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
    if second:
        runtime["second"] = second
        runtime["people"] = People(hass, runtime)
        await runtime["people"].load()
    if bridge:
        for current in instances(runtime):
            current["history"].detection.local_drafts = lambda r=current: r["state"]["profiles"]
        if entry is not None:
            await hass.config_entries.async_forward_entry_setups(entry, ["sensor"])
        for current in instances(runtime):
            _start_updates(hass, entry, current)
    return True


async def _load_second(hass, entry, primary):
    link = Store(hass, 1, DOMAIN + ".second.bridge", private=True, atomic_writes=True)
    data = await link.async_load()
    if data is None:
        return None
    validate_address(data["scale_address"], data["scale_identity"])
    # One atomic primary commit switches both targets, even across a crash.
    if primary.data.get("shared_target") == [data["scale_address"], data["scale_identity"]]:
        data["node"] = primary.data["node"]
    if (
        not data.get("secondary") or not (data.get("local_only") or data.get("managed_roster"))
        or not data["scale_identity"] or not data.get("native_sensors")
        or data["node"] != primary.data["node"]
        or {data["scale_address"], data["scale_identity"]}.intersection(
            (primary.data.get("scale_address"), primary.data.get("scale_identity"))
        )
    ):
        raise HomeAssistantError("Invalid secondary scale binding")
    store = Store(hass, 1, DOMAIN + suffix(data), private=True, atomic_writes=True)
    state = await store.async_load()
    if state is None:
        state = initial()
    if "import_state" in data:
        state = data.pop("import_state")
        check_state(state)
        await persist(store, state)
        await persist(link, data)
    check_state(state)
    bridge = Bridge(hass, link, data, primary=primary)
    history = History(hass, bridge)
    await history.load(hass)
    return {
        "store": store, "entry": entry, "state": state, "lock": asyncio.Lock(),
        "bridge": bridge, "history": history,
    }


def _start_updates(hass, entry, runtime):
    bridge, history = runtime["bridge"], runtime["history"]
    history.detection.update_notice()

    def new_roster():
        history.routes = None
        history.detection.update_notice()
        history.notify()

    bridge.changed = new_roster

    async def collect(_now):
        if not history.closed and not history.lock.locked():
            async with history.lock:
                if history.closed:
                    return
                await history.sync_members()
                if history.routes is True:
                    try:
                        await history.detection.poll()
                    except (ValueError, TypeError, OSError, HomeAssistantError):
                        # The optional discovery page cannot block ordinary history.
                        pass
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
            if history.closed:
                return
            try:
                await bridge.refresh()
            except (Invalid, OSError, HomeAssistantError):
                # Preserve the snapshot while ESPHome or storage is offline.
                return

    runtime["unsubscribe"] = async_track_time_interval(
        hass, refresh, timedelta(seconds=20)
    )


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the UI but preserve backups across removal and reinstallation."""
    runtime = hass.data[DOMAIN]
    if (
        entry is not None
        and runtime["bridge"]
        and not await hass.config_entries.async_unload_platforms(entry, ["sensor"])
    ):
        return False
    for current in instances(runtime):
        await _stop_updates(current)
    frontend.async_remove_panel(hass, PANEL)
    hass.data.pop(DOMAIN)
    return True


async def _stop_updates(runtime):
    async with runtime["lock"]:
        if "unsubscribe" in runtime:
            runtime["unsubscribe"]()
            runtime["stop_history"]()
            async with runtime["history"].lock:
                runtime["history"].closed = True
                runtime["history"].detection.update_notice(closing=True)
        runtime.pop("key_offer", None)
        if review := runtime.get("android_review"):
            android.discard(runtime, review[4]["token"])


@websocket_api.websocket_command(
    {
        vol.Optional("scale"): str,
        vol.Required("type"): f"{DOMAIN}/manage",
        vol.Required("action"): vol.In(
            (
                "get",
                "assign_user",
                "ignore_user",
                "recheck_users",
                "edit_reader",
                "android_preview",
                "android_apply",
                "android_cancel",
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
        vol.Optional("prepare_member"): bool,
        vol.Optional("confirmed"): bool,
        vol.Optional("token"): str,
        vol.Optional("include_scale_backup"): bool,
        vol.Optional("sync"): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_manager(hass, connection, msg):
    """Serialize revisions from different browser sessions."""
    runtime = selected(hass, msg)
    if runtime is None:
        connection.send_error(msg["id"], "offline", "Manager is unavailable")
        return
    async with runtime["lock"]:
        if selected(hass, msg) is not runtime:
            connection.send_error(msg["id"], "offline", "Manager was unloaded")
            return
        current = runtime["state"]
        bridge = runtime["bridge"]
        queue = False
        if msg["action"] in ("android_preview", "android_cancel"):
            try:
                if msg["action"] == "android_cancel":
                    android.discard(runtime, msg.get("token"))
                    connection.send_result(msg["id"], None)
                else:
                    result = android.preview(runtime, msg, connection, hass.config.time_zone)
                    connection.send_result(msg["id"], result)
            except Invalid as err:
                connection.send_error(msg["id"], str(err), "Capture rejected")
            return
        if msg["action"] in ("assign_user", "ignore_user", "recheck_users"):
            history = runtime.get("history")
            try:
                require(history and not history.closed, "disabled")
                async with history.lock:
                    require(not history.closed and current["revision"] == msg.get("revision"), "stale")
                    await history.detection.decide(msg, current, history.data)
                    if msg["action"] == "assign_user":
                        history.routes = None
                        await history.sync_members()
                        history.notify()
            except Invalid as err:
                connection.send_error(msg["id"], str(err), "Association rejected")
                return
            except (OSError, HomeAssistantError):
                connection.send_error(msg["id"], "storage", "Storage error")
                return
        elif msg["action"] != "get":
            try:
                if bridge and (bridge.data["pending"] or {}).get("initial"):
                    require(msg["action"] in ("backup", "delete_backup"), "pending")
                if msg["action"] == "android_apply":
                    new = android.apply_review(runtime, msg, connection)
                else:
                    readers = None
                    if msg.get("prepare_member"):
                        require(bridge and bridge.data.get("local_only") and not bridge.data["pending"]
                                and msg["action"] in ("edit", "edit_reader"), "disabled")
                        detection = runtime["history"].detection
                        require(msg.get("target") in (detection.assigned().keys() | detection.readers().keys()), "stale")
                    if msg["action"] == "edit_reader":
                        require(bridge and not bridge.data["pending"], "pending")
                        readers = runtime["history"].detection.readers()
                    new = transition(
                        current, msg, scale_backup=bridge.scale_backup if bridge else None,
                        readers=readers,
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
                    if (bridge and bridge.data.get("local_only")
                            and new["profiles"] != current["profiles"]
                            and runtime["history"].detection.extra()):
                        history = runtime["history"]
                        async with history.lock:
                            history.routes = None
                            await history.sync_members()
                            history.notify()
                    if msg["action"] == "android_apply":
                        android.discard(runtime, msg["token"])
            except Invalid as err:
                connection.send_error(msg["id"], str(err), "Profile change rejected")
                return
            except (OSError, HomeAssistantError):
                connection.send_error(msg["id"], "storage", "Storage error")
                return
        result = {**runtime["state"], "linked": bridge is not None}
        code = (bridge.info or {}).get("model") if bridge else None
        result["model"] = SCALE_MODELS[code or DEFAULT_MODEL]
        if second := hass.data[DOMAIN].get("second"):
            result["second_scale"] = second["bridge"].data["scale_identity"]
        if bridge and msg["action"] != "android_apply" and (msg.get("watch") or msg.get("sync")):
            # A transport failure after a successful HA save is not a failed
            # add. Return the new revision so retries cannot duplicate a member.
            try:
                if queue:
                    async with runtime["history"].lock:
                        await bridge.queue_save(runtime["state"])
                result["sync"] = await bridge.profile_status(runtime["state"])
            except (Invalid, OSError, HomeAssistantError):
                result["sync"] = {"status": "unverified" if queue else "offline"}
        if history := runtime.get("history"):
            result["detection"] = history.detection.view(runtime["state"])
            result["detection"]["routed"] = history.routes is True
        if (
            bridge
            and msg.get("include_scale_backup")
            and (backup := bridge.scale_backup)
        ):
            result["backups"] = [backup, *result["backups"]]
        connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Optional("scale"): str,
        vol.Required("type"): f"{DOMAIN}/device",
        vol.Required("action"): vol.In(
            (
                "status",
                "pair",
                "pin",
                "stop_pair",
                "provision",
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
        vol.Optional("confirm_adoption"): bool,
        vol.Optional("member_count"): vol.All(int, vol.Range(min=1, max=8)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_device(hass, connection, msg):
    """Only administrators can inspect and confirm a scale transaction."""
    runtime = selected(hass, msg)
    if not runtime or not runtime["bridge"]:
        connection.send_error(msg["id"], "proxy", "No bridge configured")
        return
    if msg["action"] == "diagnostics":
        # Read-only and independent of preview tokens, pairing and writes.
        connection.send_result(msg["id"], await runtime["history"].diagnostics())
        return
    async with runtime["lock"]:
        try:
            if selected(hass, msg) is not runtime:
                raise Invalid("offline")
            if msg["action"] in ("preview", "send"):
                async with runtime["history"].lock:
                    if runtime["bridge"].data.get("local_only"):
                        history = runtime["history"]
                        require(history.routes is True and not history.closed and
                                runtime.get("enrollment", {}).get("expires", 0) <= time.monotonic(), "pending")
                        await runtime["bridge"].check_version()
                        try:
                            await history.detection.poll()
                        except (TypeError, ValueError):
                            raise Invalid("incomplete") from None
                    view = await runtime["bridge"].handle(runtime["state"], msg)
            else:
                view = await runtime["bridge"].handle(runtime["state"], msg)
            if msg["action"] == "status":
                view["key_source"] = await key_status(runtime["bridge"])
                view["key_backup"] = bool(runtime["bridge"].data.get("association_key"))
                bridge = runtime["bridge"]
                if (bridge.data.get("local_only") and not bridge.data["base"]["users"]
                        and not runtime["history"].detection.extra()
                        and view.get("pair") not in ("pairing", "pin", "verifying")):
                    view["scale"] = await read_scale_status(bridge)
        except Invalid as err:
            connection.send_error(msg["id"], str(err), "Device operation rejected")
            return
        except (OSError, HomeAssistantError):
            connection.send_error(msg["id"], "storage", "Storage unavailable")
            return
        connection.send_result(msg["id"], view)
