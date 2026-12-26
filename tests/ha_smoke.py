"""Exercise the actual HA Core panel registry, admin guard and Store in isolation."""

import asyncio
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from homeassistant.components.frontend import DATA_PANELS
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import Unauthorized

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from custom_components.withings_local_manager import (
    DOMAIN,
    PANEL,
    async_setup,
    async_setup_entry,
    async_unload_entry,
)
from custom_components.withings_local_manager.config_flow import ManagerFlow


async def run():
    with tempfile.TemporaryDirectory() as root:
        hass = HomeAssistant(root)
        hass.http = SimpleNamespace(async_register_static_paths=AsyncMock())
        assert await async_setup(hass, {})
        hass.http.async_register_static_paths.assert_awaited_once()
        assert await async_setup_entry(hass, None)
        assert hass.data[DATA_PANELS][PANEL].require_admin
        hass.config_entries = Mock()
        hass.config_entries.async_entries.return_value = []
        flow = ManagerFlow()
        flow.hass = hass
        assert (await flow.async_step_user())["type"] == "form"
        assert (await flow.async_step_user({}))["type"] == "create_entry"
        name = DOMAIN + "/manage"
        handler, schema = hass.data["websocket_api"][name]
        client = SimpleNamespace(
            user=SimpleNamespace(is_admin=False), send_result=Mock(), send_error=Mock()
        )

        def send(action, **values):
            handler(
                hass, client, schema(dict(id=1, type=name, action=action, **values))
            )

        try:
            send("get")
        except Unauthorized:
            pass
        else:
            raise AssertionError("Non-admin accepted")
        client.user.is_admin = True
        send("get")
        await hass.async_block_till_done(wait_background_tasks=True)
        old = client.send_result.call_args.args[1]
        example = {
            "name": "Example",
            "initials": "EX",
            "birth_date": "",
            "sex": "unspecified",
            "height_cm": 172,
            "weight_kg": 72.5,
            "screens": ["weight"],
        }
        send("add", data=example, revision=old["revision"])
        await hass.async_block_till_done(wait_background_tasks=True)
        client.send_error.assert_not_called()
        saved = client.send_result.call_args.args[1]
        assert saved["profiles"][0]["initials"] == "EX"
        send("backup", revision=old["revision"])
        await hass.async_block_till_done(wait_background_tasks=True)
        assert client.send_error.call_args.args[1] == "stale"
        assert await async_unload_entry(hass, None)
        assert PANEL not in hass.data[DATA_PANELS]
        send("get")
        await hass.async_block_till_done(wait_background_tasks=True)
        assert client.send_error.call_args.args[1] == "offline"
        assert await async_setup_entry(hass, None)
        assert hass.data[DOMAIN]["state"] == saved
        assert await async_unload_entry(hass, None)
        print(
            "PASS HA Core panel registration, permissions, stale revision, persistence and reload"
        )


if __name__ == "__main__":
    asyncio.run(run())
