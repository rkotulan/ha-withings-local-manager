"""Exercise the actual HA Core panel registry, admin guard and Store in isolation."""

import asyncio
import json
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
        assert {**hass.data[DOMAIN]["state"], "linked": False} == saved
        assert await async_unload_entry(hass, None)
        # Connect a synthetic proxy. Importing must not overwrite existing edits.
        original = {**saved["profiles"][0], "screens": ["weight", "heart_rate"]}
        base = {"profiles": [original], "users": [{"id": 123, "sn": "EX", "ft": []}]}
        seed = Path(root, DOMAIN + "_bootstrap.json")
        seed.write_text(json.dumps({"node": "test", "access": "a" * 64, "base": base}))
        assert await async_setup_entry(hass, None)
        assert hass.data[DOMAIN]["state"]["profiles"] == saved["profiles"]
        seed.unlink()
        name = DOMAIN + "/device"
        handler, schema = hass.data["websocket_api"][name]
        api = AsyncMock()
        node = SimpleNamespace(
            available=True,
            device_info=SimpleNamespace(name="test"),
            services={1: SimpleNamespace(name="wlm_control")},
            client=api,
        )
        hass.config_entries.async_loaded_entries.return_value = [
            SimpleNamespace(data={"noise_psk": "mock"}, runtime_data=node)
        ]

        async def act(action, reply="|idle|idle", error=None, **params):
            api.execute_service.return_value = SimpleNamespace(
                success=True, response_data=json.dumps({"result": reply})
            )
            client.send_error.reset_mock()
            client.send_result.reset_mock()
            send(action, revision=saved["revision"], **params)
            await hass.async_block_till_done(wait_background_tasks=True)
            if error:
                assert client.send_error.call_args.args[1] == error
                client.send_result.assert_not_called()
                return
            client.send_error.assert_not_called()
            return client.send_result.call_args.args[1]

        planned = await act("preview")
        assert planned["mode"] == "screens" and "access" not in planned
        await act("send", target=planned["token"], error="invalid")
        assert api.execute_service.await_count == 1
        ticket = (await act("preview"))["token"]
        await act("send", ticket + "|queued|idle", target=ticket, confirmed=True)
        assert api.execute_service.call_args.args[1]["payload_hex"].startswith("01050c")
        await act("send", target=ticket, confirmed=True, error="stale")
        await act("cancel", ticket + "|cancelled|idle", target=ticket)
        ticket = (await act("preview"))["token"]
        await act("send", ticket + "|queued|idle", target=ticket, confirmed=True)
        assert await async_unload_entry(hass, None)
        assert await async_setup_entry(hass, None)
        assert (await act("status"))["status"] == "uncertain"
        await act("preview", error="pending")
        assert not (await act("status", ticket + "|ack|idle"))["changed"]
        await act("pin", pin="12345", error="pin")
        assert await async_unload_entry(hass, None)
        print(
            "PASS HA Core panel registration, permissions, stale revision, persistence and reload"
        )


if __name__ == "__main__":
    asyncio.run(run())
