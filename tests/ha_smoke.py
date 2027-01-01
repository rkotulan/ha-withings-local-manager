"""Exercise the actual HA Core panel registry, admin guard and Store in isolation."""

import asyncio
import base64
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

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
    migration,
    sensor,
)
from custom_components.withings_local_manager.config_flow import ManagerFlow
from custom_components.withings_local_manager.bridge import Bridge
from custom_components.withings_local_manager.model import Invalid
from custom_components.withings_local_manager.history import merge
from custom_components.withings_local_manager.records import restore as restore_ledger, FORMAT as LEDGER_FORMAT
from custom_components.withings_local_manager.library import page as records_page
from custom_components.withings_local_manager.onboarding import ROSTER, candidates, connect


async def check_address_bootstrap():
    mac, identity = "02:00:00:00:00:05", "02:00:00:00:00:07"
    pending = "1|0.15.0|WBS13|1|pending||72"
    ready = pending.replace("pending|", f"{mac}|{identity}")
    link = {
        "base": {"users": [{"id": 72}]}, "archive": {},
        "scale_address": mac, "scale_identity": identity,
    }
    bridge = Bridge(None, None, link)
    bridge.call = AsyncMock(side_effect=[pending, "ok", ready, ready])
    await bridge.check_version()
    await bridge.check_version()
    assert [c.args for c in bridge.call.await_args_list] == [
        ("info",), ("bind_target", mac, identity), ("info",), ("info",)
    ]
    for replies in ([pending + "1"], [pending, "ok", pending],
                    [pending, "ok", ready.replace(mac, identity)], [pending, None]):
        bridge.call = AsyncMock(side_effect=replies)
        try:
            await bridge.check_version()
        except Invalid:
            assert bridge.info is None
        else:
            raise AssertionError("Mismatched proxy accepted")
    managed = pending.replace("72", "managed")
    bound = ready.replace("72", "managed")
    bridge.call = AsyncMock(side_effect=[managed, "ok", bound])
    await bridge.check_version()
    assert bridge.info["managed"] and bridge.info["model"] == "WBS13" and not bridge.info["users"]
    bridge.call = AsyncMock(return_value=managed.replace("WBS13", "UNTESTED"))
    try:
        await bridge.check_version()
    except Invalid:
        assert bridge.call.await_count == 1
    else:
        raise AssertionError("Unknown scale model accepted")
    link["local_only"] = True
    bridge.call = AsyncMock(return_value=managed)
    try:
        await bridge.check_version()
    except Invalid:
        assert bridge.call.await_count == 1
    else:
        raise AssertionError("Managed proxy accepted in learning mode")
    bridge.call = AsyncMock(side_effect=[
        pending.replace("72", "learn"), "ok", ready.replace("72", "learn")
    ])
    await bridge.check_version()
    assert bridge.info["users"] == []
    print("PASS M26 binding, reconnect, learning, roster and target mismatch")


async def check_entity_transfer():
    pid = "a" * 32
    rows = [
        dict(entity=f"sensor.old_{key}", unique=f"old_{key}", uuid=f"id_{key}",
             profile=pid, field=key)
        for key in ("weight", "measured_at")
    ]
    plan = dict(
        format="withings-entity-transfer/1", direction="import", node="proxy",
        manager="manager", source="esp", device="device", entities=rows,
        address="02:00:00:00:00:01", identity="02:00:00:00:00:02",
    )
    items = {
        row["entity"]: SimpleNamespace(
            id=row["uuid"], domain="sensor", platform="esphome", config_entry_id="esp",
            unique_id=row["unique"], device_id="device", config_subentry_id=None,
            capabilities={}, original_device_class=None, unit_of_measurement=None,
        ) for row in rows
    }

    def move(entity, platform, *, new_unique_id, new_config_entry_id, new_device_id):
        item = items[entity]
        item.platform, item.unique_id = platform, new_unique_id
        item.config_entry_id, item.device_id = new_config_entry_id, new_device_id

    reg = Mock()
    reg.async_get.side_effect = lambda key: items.get(key) or next(
        (item for item in items.values() if item.id == key), None
    )
    reg.async_get_entity_id.return_value = None
    reg.async_update_entity_platform.side_effect = move
    bridge = SimpleNamespace(
        data={"node": "proxy", "base": {"profiles": [{"id": pid, "screens": [1]}]}},
        commit=AsyncMock(side_effect=OSError),
    )
    entry = SimpleNamespace(entry_id="manager")
    with tempfile.TemporaryDirectory() as root, patch.object(
        migration.er, "async_get", return_value=reg
    ), patch.object(migration, "entity_sources", return_value={}):
        hass = HomeAssistant(root)
        hass.config_entries = Mock()
        hass.config_entries.async_get_entry.return_value = SimpleNamespace(domain="esphome")
        path = Path(root) / f"{DOMAIN}_migration.json"
        path.write_text(json.dumps(plan))
        (Path(root) / f"{DOMAIN}_history.json").write_text(
            json.dumps({"sensor.old_weight": pid})
        )
        try:
            await migration.apply_plan(hass, entry, bridge)
        except OSError:
            assert all(i.platform == "esphome" for i in items.values())
        else:
            raise AssertionError("Expected failed storage write")
        bridge.commit = AsyncMock(side_effect=lambda data: setattr(bridge, "data", data))
        await migration.apply_plan(hass, entry, bridge)
        assert all(i.platform == DOMAIN for i in items.values())
        bridge.data["pending"] = True
        await migration.apply_plan(hass, entry, bridge)
        bridge.commit.assert_awaited_once()
        # A stale plan in /config must not block startup after a user rename
        # or deletion, even when the roster has pending edits.
        items["sensor.renamed"] = items.pop("sensor.old_weight")
        await migration.apply_plan(hass, entry, bridge)
        removed = items.pop("sensor.renamed")
        await migration.apply_plan(hass, entry, bridge)
        bridge.commit.assert_awaited_once()
        items["sensor.old_weight"] = removed
        bridge.data["pending"] = None
        plan["direction"] = "restore"
        path.write_text(json.dumps(plan))
        await migration.apply_plan(hass, entry, bridge)
        assert all(items[r["entity"]].unique_id == r["unique"] for r in rows)
        assert not bridge.data.get("native_sensors")
        await hass.async_stop()


async def check_android():
    with tempfile.TemporaryDirectory() as root:
        hass = HomeAssistant(root)
        hass.http = SimpleNamespace(async_register_static_paths=AsyncMock())
        await async_setup(hass, {})
        paths = hass.http.async_register_static_paths.await_args.args[0]
        assert any(p.url_path.endswith("/android.js") for p in paths)
        originals = [
            dict(name="Original", initials="ORG", id="a"*32, birth_date="",
                 weight_kg=72, height_cm=170, sex="male", screens=["weight"]),
            dict(name="Untouched", initials="UNT", id="b"*32, birth_date="",
                 weight_kg=63, height_cm=165, sex="female", screens=["weight"]),
        ]
        base = {"profiles":originals, "users":[{"id":11, "sn":"ORG"}, {"id":22, "sn":"UNT"}]}
        Path(root, DOMAIN + "_bootstrap.json").write_text(json.dumps({
            "node":"test", "access":"a"*64, "base":base}))
        await async_setup_entry(hass, None)
        runtime = hass.data[DOMAIN]
        bridge = runtime["bridge"]
        mac = "02:00:00:00:00:01"
        bridge.info = {"identity":mac, "model":"WBS13"}
        bridge.call = AsyncMock(side_effect=AssertionError("Unexpected device call"))
        name = DOMAIN + "/manage"
        handler, schema = hass.data["websocket_api"][name]
        client = SimpleNamespace(user=SimpleNamespace(is_admin=True), send_result=Mock(), send_error=Mock())
        async def send(action, error=None, **kw):
            client.send_result.reset_mock()
            client.send_error.reset_mock()
            handler(hass, client, schema(dict(type=name, id=1, revision=runtime["state"]["revision"],
                                               action=action, **kw)))
            await hass.async_block_till_done(wait_background_tasks=True)
            if error:
                assert client.send_error.call_args.args[1] == error
                return
            client.send_error.assert_not_called()
            return client.send_result.call_args.args[1]

        one = dict(id=11, sn="ORG", fn="Example A", bd=631148400, sx=0,
                   ht=1.84, wt=78.125, screens=["weight","muscle_mass","fat_mass"])
        doc = dict(at=1750000000000, identity=mac, firmware=1311,
                   users=[one, dict(one, id=33, sn="NEW", fn="New person")])
        await send("android_preview", "wrong_scale", data=dict(doc, identity=mac[:-1]+"2"))
        await send("android_preview", "capture_model", data=dict(doc, firmware=123))
        await send("android_preview", "invalid", data=dict(doc, users=[dict(one, extra=True)]))
        await send("android_preview", "invalid", data=dict(doc, users=[one,one]))
        view = await send("android_preview", data=doc)
        assert view["verified"] and view["kept"] == 1 and runtime["state"]["profiles"] == originals
        args = dict(token=view["token"], data={"selected":[0]})
        await send("android_apply", "invalid", **args)
        await send("android_apply", "invalid", confirmed=True, sync=True, **args)
        await send("android_cancel", token=view["token"])
        await send("android_apply", "stale", confirmed=True, **args)
        args["token"] = (await send("android_preview", data=doc))["token"]
        await send("backup")
        await send("android_apply", "stale", confirmed=True, **args)
        args["token"] = (await send("android_preview", data=doc))["token"]
        saved = await send("android_apply", confirmed=True, **args)
        await send("android_apply", "stale", confirmed=True, **args)
        assert saved["review_required"] and saved["backups"][0]["profiles"] == originals
        edited, unchanged = saved["profiles"]
        assert edited["id"] == originals[0]["id"] and edited["name"] == "Example A"
        assert edited["weight_kg"] == 78.125 and edited["screens"] == one["screens"]
        assert unchanged == originals[1] and bridge.data["base"] == base
        assert not bridge.data["pending"] and not runtime["history"].data
        bridge.call.assert_not_called()
        await async_unload_entry(hass, None)
        await async_setup_entry(hass, None)
        runtime = hass.data[DOMAIN]
        assert runtime["state"]["profiles"] == saved["profiles"]
        restored = await send("restore",target=saved["backups"][0]["id"])
        assert restored["profiles"] == originals
        await async_unload_entry(hass, None)
        await hass.async_stop()
        print("PASS M34 HA Core review, address, confirmation, stale guard, no proxy writes, restart and restore")


async def run():
    await check_android()
    await check_address_bootstrap()
    await check_entity_transfer()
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
        assert {**hass.data[DOMAIN]["state"], "linked": False, "model": {
            "code": "WBS13", "name": "Body Smart", "tested_firmware": 1311
        }} == saved
        assert await async_unload_entry(hass, None)
        # Connect a synthetic proxy. Importing must not overwrite existing edits.
        original = {**saved["profiles"][0], "screens": ["weight", "heart_rate"]}
        base = {"profiles": [original], "users": [{"id": 123, "sn": "EX", "ft": []}]}
        seed = Path(root, DOMAIN + "_bootstrap.json")
        seed.write_text(json.dumps({"node": "test", "access": "a" * 64, "base": base}))
        entity = "sensor.test_weight"
        Path(root, DOMAIN + "_history.json").write_text(
            json.dumps({entity: original["id"]})
        )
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

        permissions = "|idle|idle|1|screens"
        v3 = False
        v4 = False

        async def act(action, reply="|idle|idle", error=None, **params):
            def response(service, args, **kwargs):
                result = permissions if args["operation"] == "status_v2" else reply
                if args["operation"] == "info":
                    result = "rejected"
                if args["operation"] == "status_v3":
                    result = permissions if v3 else "rejected"
                if args["operation"] == "status_v4":
                    result = permissions if v4 else "rejected"
                return SimpleNamespace(
                    success=True, response_data=json.dumps({"result": result})
                )

            api.execute_service.side_effect = response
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
        assert api.execute_service.await_count == 4
        permissions = "rejected"
        legacy = await act("status")
        assert legacy["writes"] == "none" and not legacy["can_pair"]
        await act("pair", error="disabled")
        await act("preview", error="disabled")
        permissions = "|idle|idle|1|screens"
        ticket = (await act("preview"))["token"]
        permissions = "|idle|idle|0|none"
        await act("send", target=ticket, confirmed=True, error="disabled")
        assert hass.data[DOMAIN]["bridge"].data["pending"] is None
        permissions = "|idle|idle|1|screens"
        assert (await act("pair", "|idle|pairing"))["pair"] == "pairing"
        permissions = "|idle|pin|1|screens"
        await act("preview", error="pending")
        assert (await act("stop_pair", "|idle|pair_cancelled"))[
            "pair"
        ] == "pair_cancelled"
        assert (await act("pin", "|idle|verifying", pin="001234"))[
            "pair"
        ] == "verifying"
        permissions = "|idle|verifying|1|screens"
        await act("pin", pin="001234", error="pin")
        permissions = "|idle|paired|1|screens"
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
        permissions = ticket + "|ack|idle|1|screens"
        assert not (await act("status"))["changed"]
        draft = hass.data[DOMAIN]["state"]["profiles"][0]
        draft["height_cm"] = 174
        await act("preview", error="disabled")
        permissions = ticket + "|ack|idle|1|profiles"
        full = await act("preview")
        assert full["mode"] == "profiles" and not full["screens_only"]
        assert "wire" not in full and "users" not in full
        ticket = full["token"]
        await act("send", ticket + "|queued|idle", target=ticket, confirmed=True)
        assert api.execute_service.call_args.args[1]["payload_hex"].startswith("01010d")
        permissions = ticket + "|ack|idle|1|profiles"
        assert not (await act("status"))["changed"]
        assert (
            hass.data[DOMAIN]["bridge"].data["previous"]["profiles"][0]["height_cm"]
            == 172
        )
        await act("pin", pin="12345", error="pin")
        # M6 confirms the roster and screen groups separately.
        v4 = True
        bridge = hass.data[DOMAIN]["bridge"]
        rows = hass.data[DOMAIN]["state"]["profiles"]
        extra = dict(
            draft,
            id="f" * 32,
            name="Test",
            initials="TT",
            sex="female",
            birth_date="1991-04-04",
        )
        rows.append(extra)
        draft["height_cm"] = 175
        preview = await act("preview")
        assert preview["profile_queue"] and preview["old_values"] == [
            {"height_cm": 174},
            {},
        ]
        assert preview["changes"]["added"] == ["TT"]
        prior, ticket = ticket, preview["token"]
        await act(
            "send", ticket + "|profiles_queued|idle", target=ticket, confirmed=True
        )
        args = api.execute_service.call_args.args[1]
        assert args["operation"] == "profiles" and args["payload_hex"].startswith(
            prior + "|01010d"
        )
        assert bridge.monitoring and not bridge.queued_screens
        assert len(bridge.data["profile_backup"]) == 1
        assert bridge.data["profile_backup"][0]["height_cm"] == 174
        permissions = "|idle|idle|0|profiles"
        assert (await act("status"))["status"] == "uncertain"
        await bridge.refresh()
        assert api.execute_service.call_args.args[1]["operation"] == "status_v4"
        draft["height_cm"] = 176
        retry = await act("preview")
        assert retry["recovery"] and retry["review_profiles"][0]["height_cm"] == 175
        await act("send", target=retry["token"], confirmed=True, error="recovery")
        ticket = (await act("preview"))["token"]
        await act(
            "send",
            ticket + "|profiles_queued|idle",
            target=ticket,
            confirmed=True,
            confirm_recovery=True,
        )
        assert (
            api.execute_service.call_args.args[1]["payload_hex"]
            == "|" + args["payload_hex"].split("|")[1]
        )
        permissions = ticket + "|profiles_received|idle|0|profiles"
        assert (await act("status"))["status"] == "profiles_received"
        assert bridge.data["pending"]["received"]
        permissions = ticket + "|screens_retry|idle|0|profiles"
        assert (await act("status"))["status"] == "screens_retry"
        await act("preview", error="pending")
        assert len(bridge.data["base"]["users"]) == 1
        permissions = ticket + "|ack|idle|0|profiles"
        await bridge.refresh()
        assert len(bridge.data["base"]["users"]) == 2 and not bridge.monitoring
        assert bridge.data["base"]["users"][0]["id"] == 123
        rows.pop()
        draft["height_cm"] = 174
        preview = await act("preview")
        assert preview["changes"]["removed"] == ["TT"]
        await act("send", target=preview["token"], confirmed=True, error="removal")
        assert not bridge.data["pending"]
        ticket = (await act("preview"))["token"]
        await act(
            "send",
            ticket + "|profiles_queued|idle",
            target=ticket,
            confirmed=True,
            confirm_removal=True,
        )
        permissions = ticket + "|screens_retry|idle|0|profiles"
        await act("status")
        permissions = "|idle|idle|0|profiles"
        partial = await act("status")
        assert partial["screens_unconfirmed"] and partial["changed"]
        assert len(partial["profile_backup"]) == 2 and not bridge.data["pending"]
        preview = await act("preview")
        assert preview["mode"] == "screens"
        ticket = preview["token"]
        await act("send", ticket + "|queued|idle", target=ticket, confirmed=True)
        assert api.execute_service.call_args.args[1]["operation"] == "screens"
        permissions = ticket + "|ack|idle|0|profiles"
        assert not (await act("status"))["screens_unconfirmed"]
        v4 = False
        # A screen-only handoff survives HA and proxy restarts. A local
        # draft edit must never leak into a re-delivery without approval.
        v3 = True
        draft["screens"] = ["weight", "heart_rate"]
        permissions = "|idle|idle|0|screens"
        first = (await act("preview"))["token"]
        queued = await act("send", first + "|queued|idle", target=first, confirmed=True)
        assert queued["durable"] and not queued["changed"]
        payload = api.execute_service.call_args.args[1]["payload_hex"]
        assert payload.startswith("|01050c")
        assert await async_unload_entry(hass, None)
        assert await async_setup_entry(hass, None)
        bridge = hass.data[DOMAIN]["bridge"]
        await bridge.refresh()
        assert api.execute_service.call_args.args[1]["payload_hex"] == payload
        assert bridge.data["pending"]["ticket"] == first
        draft = hass.data[DOMAIN]["state"]["profiles"][0]
        draft.update(height_cm=174, screens=["weight", "fat_mass"])
        permissions = first + "|retry|idle|0|screens"
        view = await act("status")
        assert view["replace"] and view["changed"] and view["status"] == "retry"
        assert (
            bridge.data["pending"]["base"]["profiles"][0]["screens"][-1] == "heart_rate"
        )
        second = (await act("preview"))["token"]
        await act("send", second + "|queued|idle", target=second, confirmed=True)
        args = api.execute_service.call_args.args[1]
        assert args["operation"] == "screens" and args["payload_hex"].startswith(
            first + "|01050c"
        )
        assert bridge.data["pending"]["ticket"] == second
        permissions = second + "|sending|idle|0|screens"
        await act("preview", error="pending")
        permissions = second + "|ack|idle|0|screens"
        await bridge.refresh()
        assert not bridge.data["pending"] and bridge.data["last"] == "ack"
        assert bridge.data["base"]["profiles"][0]["screens"] == ["weight", "fat_mass"]
        count = api.execute_service.await_count
        await bridge.refresh()
        assert api.execute_service.await_count == count
        draft.update(screens=["weight"])
        third = (await act("preview"))["token"]
        await act("send", third + "|queued|idle", target=third, confirmed=True)
        permissions = third + "|refused|idle|0|screens"
        await bridge.refresh()
        assert not bridge.data["pending"] and bridge.data["last"] == "refused"
        assert bridge.data["base"]["profiles"][0]["screens"] == ["weight", "fat_mass"]
        fourth = (await act("preview"))["token"]
        await act("send", fourth + "|queued|idle", target=fourth, confirmed=True)
        permissions = fourth + "|uncertain|idle|0|screens"
        await bridge.refresh()
        permissions = "|idle|idle|0|screens"
        assert not bridge.queued_screens
        assert (await act("status"))["status"] == "uncertain"
        assert api.execute_service.call_args.args[1]["operation"] == "status_v3"
        sample = {
            "ok": 3,
            "failed": 1,
            "phase": "complete",
            "error": "timeout",
            "error_phase": "read",
            "rssi": -70,
            "groups": 31,
            "expected": 31,
            "ms": 6000,
            "seen": 1750000000,
            "success": 1750000006,
            "failure": 1749999999,
            "retries": 2,
            "storage": "flash",
            "queued": 12,
            "capacity": 256,
            "restored": 6,
            "secret": "must not leave the bridge",
        }
        client.user.is_admin = False
        try:
            send("diagnostics")
        except Unauthorized:
            pass
        else:
            raise AssertionError("Non-admin diagnostics accepted")
        client.user.is_admin = True
        diag = await act("diagnostics", json.dumps(sample))
        assert diag["state"] == "online" and diag["transfer"]["queued"] == 12
        assert "secret" not in diag["transfer"]
        assert (await act("diagnostics", "rejected"))["state"] == "legacy"
        assert (await act("diagnostics", json.dumps({**sample, "rssi": 90})))[
            "state"
        ] == "invalid"
        node.available = False
        offline = await act("diagnostics")
        assert offline["state"] == "offline" and offline["transfer"] is None
        node.available = True
        print(
            "PASS M8 admin diagnostics, old proxy, malformed response and offline state"
        )
        # Replay a real page shape over the encrypted-client adapter, including
        # a failed save, a lost ACK, and two identical weights seconds apart.
        history = hass.data[DOMAIN]["history"]
        at = int(time.time()) - 90
        page = [[123, t, 72.5] + [None] * 10 for t in (at + 8, at)]
        receipts = []

        def respond(service, args, **kwargs):
            if args["operation"] == "info":
                return SimpleNamespace(
                    success=True, response_data=json.dumps({"result": "rejected"})
                )
            payload = json.dumps(page, separators=(",", ":"))
            if args["operation"] == "history_ack":
                assert args["payload_hex"] == payload
                receipts.append(payload)
                if len(receipts) == 1:
                    raise TimeoutError
                payload = "ok"
            else:
                assert args["operation"] == "history"
            return SimpleNamespace(
                success=True, response_data=json.dumps({"result": payload})
            )

        api.execute_service.side_effect = respond
        with patch.object(type(history.store), "async_save", AsyncMock()):
            await history.refresh()
        assert not receipts and not history.data and not history.online
        assert history.problem == "storage" and not history.last_saved
        history.checked = -1e9
        await history.refresh()
        assert len(receipts) == 1 and not history.online
        assert (
            history.problem == "ack" and history.last_added == 2 and history.last_saved
        )
        assert len(history.data[original["id"]]["rows"]) == 2
        bad = [123, at - 5, 71] + [None] * 10
        page.extend([bad, [123, at - 7, None]])
        history.checked = -1e9
        await history.refresh()
        assert len(receipts) == 1 and len(history.data[original["id"]]["rows"]) == 2
        assert history.problem == "invalid"
        del page[2:]
        name = DOMAIN + "/history"
        handler, schema = hass.data["websocket_api"][name]
        client.user.permissions = Mock()

        async def query(error=None, **values):
            client.send_error.reset_mock()
            client.send_result.reset_mock()
            handler(
                hass, client, schema(dict(id=1, type=name, entity_id=entity, **values))
            )
            await hass.async_block_till_done(wait_background_tasks=True)
            if error:
                client.send_result.assert_not_called()
                assert client.send_error.call_args.args[1] == error
                return None
            client.send_error.assert_not_called()
            return client.send_result.call_args.args[1]

        client.user.permissions.check_entity.return_value = False
        await query(error="unauthorized")
        client.user.permissions.check_entity.return_value = True
        client.user.is_admin = False
        assert not (await query())["editable"]
        await query(at=at, exclude=True, error="unauthorized")
        client.user.is_admin = True
        assert (await query(at=at, exclude=True))["excluded"] == [at]
        assert await async_unload_entry(hass, None)
        assert await async_setup_entry(hass, None)
        view = await query()
        assert view["online"] and view["excluded"] == [at]
        assert [r[:2] for r in view["rows"]] == [[at, 72.5], [at + 8, 72.5]]
        assert receipts == [receipts[0]] * 2
        assert (await query(at=at, exclude=True))["excluded"] == [at]
        assert not (await query(at=at, exclude=False))["excluded"]
        assert (await query(at=at - 300, exclude=True))["excluded"] == [at - 300]
        # A late batch larger than one polling cycle, including another member
        # at the same second and more complete data for a known measurement.
        history = hass.data[DOMAIN]["history"]
        second, other = next(
            pair
            for pair in history.bridge.data["archive"].values()
            if pair[1]["id"] != 123
        )
        pending = [[123, at - i, 73] + [None] * 10 for i in range(1, 50)]
        pending.extend(
            [
                [other["id"], at, 55] + [None] * 10,
                [123, at, 72.5, 15] + [None] * 9,
                [123, at - 300, 71] + [None] * 10,
            ]
        )

        def drain(service, args, **kwargs):
            if args["operation"] == "info":
                return SimpleNamespace(
                    success=True, response_data=json.dumps({"result": "rejected"})
                )
            payload = json.dumps(pending[:6])
            if args["operation"] == "history_ack":
                assert payload == args["payload_hex"]
                del pending[:6]
                payload = "ok"
            return SimpleNamespace(
                success=True, response_data=json.dumps({"result": payload})
            )

        api.execute_service.side_effect = drain
        assert await history.pull() and len(pending) == 4
        assert (
            history.last_added == 48 and history.last_ack and history.problem == "none"
        )
        assert await history.pull() and not pending
        assert len(history.view(original["id"], True)["rows"]) == 52
        assert history.data[original["id"]]["rows"][str(at)][1] == 15
        assert history.data[original["id"]]["excluded"] == [at - 300]
        assert history.data[second["id"]]["rows"][str(at)][0] == 55
        assert not history.data[second["id"]]["excluded"]
        # A late pulse is a correction, not a new reading or a new setup receipt.
        original_id = original["id"]
        last = history.last_reading()
        assert last["at"] == at + 8 and last["pulse"]["state"] != "received"
        previous = dict(history.receipts)
        for kg, bpm in ((72.5, 0), (71, 99), (72.5, 77), (72.5, 80)):
            pending.append([123, at + 8, kg] + [None] * 4 + [bpm] + [None] * 5)
            assert await history.pull() and not pending
        assert history.receipts == previous and history.last_added == 0
        assert len(history.data[original_id]["rows"]) == 52
        pulse = {"state": "received", "bpm": 77}
        assert history.last_reading() == {"at": at + 8, "pulse": pulse}
        assert records_page(history, original_id, 0)["rows"][0]["pulse"] == pulse
        assert (await history.store.async_load())[original_id]["rows"][str(at + 8)][5] == 77
        print("PASS M30 durable late pulse, no phantom reading, conflicting weight and replay")
        # A pulse-only page cannot impersonate a fresh weighing, even after restart.
        t = at + 20
        pulse_row = [123, t] + [None] * 5 + [79] + [None] * 5
        weight_row = [123, t, 70.3] + [None] * 10
        pending.append(pulse_row)
        assert await history.pull() and history.last_added == 0
        assert history.receipts == previous and history.last_reading()["at"] == at + 8
        snapshot = await history.store.async_load()
        assert snapshot[original_id]["pulses"] == {str(t): 79}
        assert str(t) not in snapshot[original_id]["rows"]
        replay, _ = restore_ledger({}, {"format":LEDGER_FORMAT,"data":snapshot},set(snapshot))
        assert replay[original_id]["pulses"] == {str(t):79}
        other_uid = other["id"]
        users = {123:original_id, other_uid:second["id"], 0:"guest"}
        joined = merge(replay, [[other_uid,*weight_row[1:]], weight_row, pulse_row], users)
        assert joined[second["id"]]["rows"][str(t)][5] is None
        assert joined[original_id]["rows"][str(t)][5] == 79 and "pulses" not in joined[original_id]
        assert merge(joined, [pulse_row], users) is joined
        conflicting = [*weight_row[:7], 90, *weight_row[8:]]
        assert merge(replay, [conflicting], users)[original_id]["rows"][str(t)][5] == 79
        for bad in ([0,*pulse_row[1:]], pulse_row[:7]+[0]+[None]*5,
                    pulse_row[:3]+[10]+pulse_row[4:]):
            try:
                merge({}, [bad], users)
            except Invalid:
                pass
            else:
                raise AssertionError("Malformed pulse accepted")
        one = merge({}, [weight_row], users)
        conflicts = set()
        completed = merge(one, [[123,t,70.300003,*pulse_row[3:]]], users, conflicts)
        assert not conflicts and completed[original_id]["rows"][str(t)][5] == 79
        assert merge(one, [[123,t,70.301,*pulse_row[3:]]], users, conflicts) is one
        assert conflicts == {(123,t)}
        another = merge(one, [[0,t+1,60]+[None]*10, [123,t+3600,80]+[None]*10], users)
        assert type(history).last_reading(SimpleNamespace(data=another,bridge=history.bridge))["kind"] == "guest"
        pending.append(weight_row)
        assert await history.pull() and history.last_added == 1
        assert history.last_reading()["pulse"]["bpm"] == 79
        print("PASS M31 pulse before weight, durable ACK, guest/future, imports, float and conflicts")
        print("PASS M7 multi-page backlog, member isolation and late details")
        print("PASS M7 history persistence, replay, permissions, exclusion and restore")
        await check_library(hass, client, history, original, at)
        await check_setup(client, base, sample)
        await check_first_run(client, original, sample)
        await check_save(client, original, detected=True, first=True)
        await check_save(client, original, detected=True, first=True, partial=True)
        await check_save(client, original, detected=True)
        await check_save(client, original)
        if len(sys.argv) >= 2:
            await replay_history(hass, history, api, original["id"])
        assert await async_unload_entry(hass, None)
        print(
            "PASS HA Core panel registration, permissions, stale revision, persistence and reload"
        )


async def check_save(client, original, *, detected=False, first=False, partial=False):
    """Run the actual admin WS handler and both HA stores against a proxy stub."""
    with tempfile.TemporaryDirectory() as root:
        hass = HomeAssistant(root)
        hass.http = SimpleNamespace(async_register_static_paths=AsyncMock())
        await async_setup(hass, {})
        base = {"profiles": [original], "users": [{"id": 123, "sn": "EX", "ft": []}]}
        Path(root, DOMAIN + "_bootstrap.json").write_text(
            json.dumps({"node": "lab", "access": "a" * 64, "base": base})
        )
        await async_setup_entry(hass, None)
        runtime = hass.data[DOMAIN]
        bridge = runtime["bridge"]
        ticket, status, writes = "", "idle", "profiles"
        ops = []
        race = False

        async def call(op, job="", payload=""):
            nonlocal ticket, status
            if op == "info":
                return None
            if op == "history_members":
                return "ok"
            if op == "status_v4":
                return [ticket, status, "0", "0", writes]
            ops.append(op)
            if op == "cancel":
                assert job == ticket
                status = "sending" if race else "cancelled"
            else:
                assert payload.startswith(ticket + "|")
                assert op in ("profiles", "screens")
                ticket = job
                status = "profiles_queued" if op == "profiles" else "queued"
            return [ticket, status, "idle"]

        bridge.call = call
        name = DOMAIN + "/manage"
        handler, schema = hass.data["websocket_api"][name]

        async def invoke(action="get", error=None, **kw):
            client.send_error.reset_mock()
            client.send_result.reset_mock()
            msg = dict(
                id=1,
                type=name,
                action=action,
                revision=runtime["state"]["revision"],
                watch=True,
                **kw,
            )
            handler(hass, client, schema(msg))
            await hass.async_block_till_done(wait_background_tasks=True)
            if error:
                assert client.send_error.call_args.args[1] == error
                return
            client.send_error.assert_not_called()
            return client.send_result.call_args.args[1]

        data = {
            "name": "Trial",
            "initials": "TR",
            "sex": "male",
            "birth_date": "1990-01-01",
            "height_cm": 180,
            "weight_kg": 90,
            "screens": ["weight"],
        }
        assert "add" in (await invoke())["sync"]["eligible"]
        if detected:
            async def device(action, error=None, **kw):
                client.send_error.reset_mock()
                client.send_result.reset_mock()
                endpoint = DOMAIN + "/device"
                handle, validate = hass.data["websocket_api"][endpoint]
                message = dict(type=endpoint, action=action, id=1,
                               revision=runtime["state"]["revision"], **kw)
                handle(hass, client, validate(message))
                await hass.async_block_till_done(wait_background_tasks=True)
                if error:
                    assert client.send_error.call_args.args[1] == error
                    return
                client.send_error.assert_not_called()
                return client.send_result.call_args.args[1]

            h = runtime["history"]
            d = h.detection
            if first:
                # Empty first installation, no connection or profile backup.
                address, identity = "02:00:00:00:00:01", "02:00:00:00:00:02"
                await bridge.commit(dict(bridge.data, base={"profiles": [], "users": []},
                                    scale_address=address, scale_identity=identity,
                                    local_only=True, native_sensors=True))
                runtime["state"]["profiles"] = []
                await runtime["store"].async_save(runtime["state"])
                enabled = False
                writes = "none"
                page = "[]"
                async def learning(op, job="", payload=""):
                    nonlocal writes
                    if op == "info":
                        return f"1|0.15.0|WBS13|1|{address}|{identity}|learn"
                    if op == "rights":
                        return "profiles" if enabled else None
                    if op == "discover_users":
                        return page
                    if op == "discover_ack":
                        return "ok"
                    if op == "history":
                        return "[]"
                    if op == "manage":
                        assert enabled
                        writes = "profiles"
                        return "ok"
                    return await call(op,job,payload)
                bridge.call = learning
                await h.sync_members()
                await d.poll()
                at = int(time.time()) + 1
                page = json.dumps([[456,at,71.25],[457,at+1,70]])
                await d.poll()
                page = "[]"
                fields = {k:v for k,v in data.items() if k not in ("initials","screens")}
                for i, sample in enumerate((await invoke())["detection"]["pending"]):
                    await invoke("assign_user", token=sample["token"], confirmed=True,
                                 data={**fields,"name":f"User {i}","details":True})
                first_id, second_id = h.users()[456], h.users()[457]
                before = json.dumps(h.data)
                assert not (await invoke())["sync"]["takeover"]
                await device("preview","disabled")
                enabled = True
                assert (await invoke())["sync"]["takeover"]
                await invoke("edit_reader","details",target=first_id,prepare_member=True,
                             data=dict(data,sex="unspecified"))
                await invoke("edit_reader",target=first_id,prepare_member=True,data=data)
                await device("preview","incomplete")
                other = dict(data,initials="TT",name="Other",screens=["weight","heart_rate"])
                draft = await invoke("edit_reader",target=second_id,prepare_member=True,data=other)
                assert draft["detection"]["can_review"] and not ops
                proposal = await device("preview")
                assert proposal["initial"] and proposal["adopting"] == ["TR","TT"]
                confirm = dict(confirmed=True, confirm_adoption=True)
                await device("send","review",target=proposal["token"],member_count=1,**confirm)
                proposal = await device("preview")
                page = json.dumps([[458,at+2,61.25]])
                await device("send","incomplete",target=proposal["token"],member_count=2,**confirm)
                assert not ops and writes == "none"
                await d.save(dict(d.data,pending={}))
                page = "[]"
                async def queue_first():
                    proposal = await device("preview")
                    sent = await device("send",target=proposal["token"],member_count=2,**confirm)
                    assert sent["status"] == "profiles_queued"
                    assert bridge.data["local_only"] and not bridge.data.get("first_roster")
                    assert [u["id"] for u in bridge.data["pending"]["base"]["users"]] == [456,457]
                await queue_first()
                await invoke("edit","pending",target=second_id,data=other)
                await device("cancel",target=ticket)
                assert not bridge.data["pending"] and bridge.data["local_only"]
                await queue_first()
                if partial:
                    status = "partial"
                    await invoke()
                    assert not bridge.data.get("first_roster") and bridge.data["screens_unconfirmed"]
                    proposal = await device("preview")
                    assert proposal["mode"] == "screens" and not proposal.get("initial")
                    await device("send",target=proposal["token"],confirmed=True)
                status = "ack"
                done = await invoke()
                assert not bridge.data["local_only"] and not done["detection"]["readers"]
                assert set(done["sync"]["eligible"]) == {"add",first_id,second_id}
                assert bridge.data["first_roster"] == bridge.data["base"]
                assert h.users() == {0:"guest",456:first_id,457:second_id} and json.dumps(h.data) == before
                assert ops == ["profiles","cancel","profiles"] + (["screens"] if partial else [])
                await async_unload_entry(hass, None)
                await async_setup_entry(hass, None)
                runtime = hass.data[DOMAIN]
                bridge = runtime["bridge"]
                bridge.call = learning
                writes = "none"
                await runtime["history"].sync_members()
                assert (await invoke())["sync"]["writes"] == "profiles"
                assert bridge.data["first_roster"] == bridge.data["base"]
                assert runtime["history"].users()[457] == second_id
                endpoint = DOMAIN + "/setup"
                export, validate = hass.data["websocket_api"][endpoint]
                client.send_result.reset_mock()
                export(hass, client, validate(dict(type=endpoint, action="export_first", id=1)))
                await hass.async_block_till_done(wait_background_tasks=True)
                doc = client.send_result.call_args.args[1]
                assert doc["takeover"] and doc["base"] == bridge.data["base"] and "access" not in doc
                await async_unload_entry(hass, None)
                with tempfile.TemporaryDirectory() as restored:
                    fresh = HomeAssistant(restored)
                    fresh.http = SimpleNamespace(async_register_static_paths=AsyncMock())
                    await async_setup(fresh, {})
                    await async_setup_entry(fresh, None)
                    empty = fresh.data[DOMAIN]
                    request = dict(revision=empty["state"]["revision"],confirmed=True,node="lab",
                                   access="a"*64,document=doc)
                    with patch.object(Bridge,"call",side_effect=learning):
                        await connect(fresh, empty, request)
                        await async_unload_entry(fresh,None)
                        await async_setup_entry(fresh,None)
                        reloaded = fresh.data[DOMAIN]
                        assert reloaded["history"].users() == {0:"guest",456:first_id,457:second_id}
                        assert reloaded["state"]["profiles"] == doc["base"]["profiles"]
                        assert not reloaded["history"].data
                        await async_unload_entry(fresh,None)
                print("PASS M38 initial takeover, stale guard, cancel, IDs, backup, reload and restore, partial =",partial)
                return
            d.enabled = d.checked = True
            sample = int(time.time()) - 2
            await d.save(dict(identity=d.identity(), since=sample, ignored=[], links={},
                              pending={"456":dict(token="found", kg=71.25, at=sample)}))
            await device("preview", "incomplete")
            fields = {k:v for k,v in data.items() if k not in ("initials","screens")}
            result = await invoke("assign_user", token="found", confirmed=True,
                                  data={**fields,"details":True})
            reader, = result["detection"]["readers"]
            pid = reader["id"]
            assert pid == h.users()[456] and not result["detection"]["can_review"]
            assert all(set(p) == {"id", "name", "initials"} and p["id"] != "456"
                       for p in result["detection"]["targets"])
            entities = []
            entry = Mock()
            await sensor.async_setup_entry(hass, entry, entities.extend)
            count = len(entities)
            old_rows = json.dumps(h.data[pid])
            data["screens"] = ["weight","heart_rate","muscle_mass","fat_mass","visceral_fat"]
            await invoke("edit_reader","stale",target="missing",data=data)
            await invoke("edit_reader","invalid",target=pid,data={**data,"id":"456"})
            await invoke("edit_reader","duplicate",target=pid,data={**data,"initials":"EX"})
            await invoke("edit_reader","disabled",target=pid,data=data,sync=True)
            assert not ops
            staged = await invoke("edit_reader",target=pid,data=data)
            assert staged["profiles"] == [original,dict(data,id=pid)]
            assert staged["detection"]["can_review"] and not staged["sync"]["eligible"]
            await invoke("edit_reader","stale",target=pid,data=data)
            with patch.dict(d.data, ignored=["888"]):
                await device("preview","incomplete")
            with patch.dict(d.data["links"], {"777":{"target":pid}}):
                await device("preview","incomplete")
            writes = "screens"
            await device("preview","disabled")
            writes = "profiles"
            proposal = await device("preview")
            assert proposal["adopting"] == ["TR"]
            assert bridge.preview["base"]["users"][0] == base["users"][0]
            assert bridge.preview["base"]["users"][1]["id"] == 456
            await device("send","review",target=proposal["token"],confirmed=True)
            proposal = await device("preview")
            with patch.dict(d.data["pending"], {"789":{"token":"more","at":sample,"kg":50}}):
                await device("send","incomplete",target=proposal["token"],confirmed=True,confirm_adoption=True)
            assert not ops and not bridge.data["pending"]
            proposal = await device("preview")
            sent = await device("send",target=proposal["token"],confirmed=True,confirm_adoption=True)
            assert sent["status"] == "profiles_queued" and ops == ["profiles"]
            assert bridge.data["pending"]["base"]["users"][1]["id"] == 456
            assert (await invoke())["sync"]["members"][pid] == "profiles_queued"
            status = "ack"
            synced = await invoke()
            assert not synced["detection"]["readers"] and synced["sync"]["members"][pid] == "ack"
            assert len(entities) == count and h.users()[456] == pid and json.dumps(h.data[pid]) == old_rows
            assert pid in synced["sync"]["eligible"]
            data["screens"] = ["weight","muscle_mass","heart_rate"]
            updated = await invoke("edit", data=data, target=pid, sync=True)
            assert updated["sync"]["members"][pid] == "queued" and ops == ["profiles","screens"]
            status = "ack"
            assert (await invoke())["profiles"][-1] == dict(data,id=pid)
            entry.async_on_unload.call_args.args[0]()
            await async_unload_entry(hass, None)
            await async_setup_entry(hass, None)
            h = hass.data[DOMAIN]["history"]
            assert h.users()[456] == pid and json.dumps(h.data[pid]) == old_rows
            assert not h.detection.extra()
            await async_unload_entry(hass, None)
            print("PASS M37 first review, stale roster guard, original IDs, history, sensors, ACK and screen queue")
            return
        await invoke("add", data={**data, "birth_date": ""}, sync=True, error="details")
        assert not ops and len(runtime["state"]["profiles"]) == 1
        # Older drafts remain local until the user saves that exact profile.
        saved = await invoke("add", data=data)
        pid = saved["profiles"][-1]["id"]
        assert saved["sync"]["eligible"] == [pid] and not ops
        proposed = await invoke("edit", data=data, target=pid, sync=True)
        assert proposed["sync"]["status"] == "profiles_queued"
        assert bridge.scale_backup is None
        assert bridge.data["profile_backup"] == [original]
        assert proposed["backups"][0]["profiles"] == [original]
        first = ticket
        data["weight_kg"] = 91
        latest = await invoke("edit", data=data, target=pid, sync=True)
        assert ticket != first and ops == ["profiles", "cancel", "profiles"]
        assert bridge.data["pending"]["base"]["profiles"] == latest["profiles"]
        assert latest["sync"]["members"][pid] == "profiles_queued"
        await invoke("edit", data=data, target=pid, sync=True)
        assert len(ops) == 3
        status = "sending"
        await invoke(
            "edit",
            data={**data, "height_cm": 175},
            target=pid,
            sync=True,
            error="pending",
        )
        assert len(ops) == 3
        status = "ack"
        assert (await invoke())["sync"]["members"][pid] == "ack"
        assert len(bridge.data["base"]["profiles"]) == 2
        listed = await invoke(include_scale_backup=True)
        backup = listed["backups"][0]
        assert backup["kind"] == "scale" and backup["profiles"] == [original]
        assert (
            backup["created"] and listed["backups"][1:] == runtime["state"]["backups"]
        )
        await invoke("delete_backup", target=backup["id"], error="invalid")
        # A legacy protected snapshot is still recoverable with no date.
        created = bridge.data.pop("profile_backup_at")
        legacy = (await invoke(include_scale_backup=True))["backups"][0]
        assert legacy["created"] is None and legacy["id"] == "scale-legacy"
        await invoke("restore", target=backup["id"], error="stale")
        draft = await invoke("restore", target=legacy["id"], include_scale_backup=True)
        assert draft["profiles"] == [original] and draft["review_required"]
        assert draft["backups"][1]["profiles"] == latest["profiles"]
        assert bridge.data["base"]["profiles"] == latest["profiles"]
        assert not bridge.data["pending"] and len(ops) == 3
        await invoke("restore", target=draft["backups"][1]["id"])
        bridge.data["profile_backup_at"] = created
        print("PASS M22 protected backup, legacy, stale, local restore and undo")
        writes = "screens"
        await invoke(
            "edit",
            data={**data, "height_cm": 175},
            target=pid,
            sync=True,
            error="disabled",
        )
        for screen in ("fat_mass", "muscle_mass"):
            data["screens"] = ["weight", screen]
            await invoke("edit", data=data, target=pid, sync=True)
        assert ops[-2:] == ["screens", "screens"]
        status, writes = "ack", "profiles"
        await invoke()
        draft = await invoke("restore", target=runtime["state"]["backups"][0]["id"])
        assert not draft["sync"]["eligible"]
        await invoke("edit", data=data, target=pid, sync=True, error="pending")
        await invoke("delete", target=pid, sync=True, error="disabled")
        assert len(ops) == 5
        await invoke("restore", target=runtime["state"]["backups"][0]["id"])
        third = {**data, "initials": "P3"}
        added = await invoke("add", data=third, sync=True)
        assert len(added["profiles"]) == 3 and ops[-1] == "profiles"
        race = True
        lost = await invoke(
            "edit", data={**data, "weight_kg": 89}, target=pid, sync=True
        )
        assert ops[-1] == "cancel" and lost["sync"]["status"] == "unverified"
        assert bridge.data["pending"]["base"]["profiles"] == added["profiles"]
        status = "uncertain"
        assert not (await invoke())["sync"]["eligible"]
        await async_unload_entry(hass, None)
        print(
            "PASS M21 one-click save, replacement, ACK, protected restores and cancellation race"
        )


async def check_key(hass, runtime, client, key_writes):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    name = DOMAIN + "/association"
    handler, schema = hass.data["websocket_api"][name]
    psk = bytes(range(32))
    hass.config_entries.async_loaded_entries.return_value[0].data["noise_psk"] = (
        base64.b64encode(psk).decode()
    )

    async def request(action, error=None, **extra):
        client.send_error.reset_mock()
        client.send_result.reset_mock()
        handler(
            hass,
            client,
            schema(
                dict(
                    type=name,
                    id=1,
                    action=action,
                    node="lab",
                    revision=runtime["state"]["revision"],
                    **extra,
                )
            ),
        )
        await hass.async_block_till_done(wait_background_tasks=True)
        if error:
            assert client.send_error.call_args.args[1] == error
            client.send_result.assert_not_called()
            return
        client.send_error.assert_not_called()
        return client.send_result.call_args.args[1]

    client.user.is_admin = False
    try:
        await request("prepare")
    except Unauthorized:
        pass
    else:
        raise AssertionError("non-admin allowed")
    client.user.is_admin = True
    for secret in (b" " * 32, b"Z" * 32, b"T" * 32):
        offer = await request("prepare")
        public = serialization.load_der_public_key(base64.b64decode(offer["public"]))
        encrypted = public.encrypt(
            secret, padding.OAEP(padding.MGF1(hashes.SHA256()), hashes.SHA256(), None)
        )
        args = {
            "token": offer["token"],
            "confirmed": True,
            "envelope": base64.b64encode(encrypted).decode(),
        }
        if secret.startswith(b" "):
            await request("save", "key_format", **args)
            assert not key_writes
            continue
        assert await request("save", **args) == {"source": "stored"}
        await request("save", "stale", **args)
    assert len(key_writes) == 2
    # HA now keeps the key encrypted at rest so an ESP swap needs no re-pairing.
    assert bytes.fromhex(runtime["bridge"].data["association_key"]) == secret
    blob = bytes.fromhex(key_writes[-1])
    wrapping = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"withings_local_manager/nvs/v1",
    ).derive(psk)
    assert len(blob) == 60 and secret not in blob
    assert (
        AESGCM(wrapping).decrypt(blob[:12], blob[12:], b"wlm/v1|02:00:00:00:00:01|")
        == secret
    )
    if len(sys.argv) >= 3:
        await asyncio.to_thread(
            subprocess.run,
            [sys.argv[2]],
            input=" ".join([wrapping.hex(), *key_writes]),
            check=True,
            timeout=10,
            text=True,
        )
    # Restore to a replaced or reset ESP: re-seal the stored key, no re-entry.
    await request("restore", "disabled", confirmed=True)  # node already has the key
    key_writes.clear()  # emulate a fresh node with no stored key
    saved = runtime["bridge"].data.pop("association_key")
    await request("restore", "disabled", confirmed=True)  # nothing backed up to restore
    runtime["bridge"].data["association_key"] = saved
    await request("restore", "invalid")  # a restore must be confirmed
    assert await request("restore", confirmed=True) == {"source": "stored"}
    assert len(key_writes) == 1
    again = bytes.fromhex(key_writes[-1])
    assert (
        AESGCM(wrapping).decrypt(again[:12], again[12:], b"wlm/v1|02:00:00:00:00:01|")
        == secret
    )
    assert "key_offer" not in runtime
    print(
        "PASS M23 admin, sealed transfer, invalid data, replay, HA key backup and restore"
    )


async def check_detection(hass, client, node, target, wire):
    """Run passive enrollment against the actual admin WS, sensors and HA Store."""
    from homeassistant.components import persistent_notification as notices
    runtime = hass.data[DOMAIN]
    h = runtime["history"]
    original = node.client.execute_service
    await runtime["store"].async_save(runtime["state"])
    before = json.dumps(runtime["bridge"].data)
    old_state = json.dumps(runtime["state"])
    sample = int(time.time()) + 5
    found = [[8101, sample, 71.25], [8102, sample, 61.5], [8103, sample, 65.5]]
    page = json.dumps(found)
    acks, measurements = [], []

    async def proxy(service, args, **kwargs):
        op = args["operation"]
        if op == "discover_users":
            reply = page
        elif op == "discover_ack":
            acks.append(args["payload_hex"])
            reply = "ok"
        elif op == "history":
            reply = json.dumps(measurements)
        elif op == "history_ack":
            reply = "ok"
        else:
            assert op in ("info", "history_members"), op
            return await original(service, args, **kwargs)
        return SimpleNamespace(success=True, response_data=json.dumps({"result": reply}))

    async def manage(action="get", error=None, **args):
        name = DOMAIN + "/manage"
        handler, schema = hass.data["websocket_api"][name]
        client.send_result.reset_mock()
        client.send_error.reset_mock()
        handler(hass, client, schema(dict(type=name, id=1, revision=runtime["state"]["revision"],
                                          action=action, **args)))
        await hass.async_block_till_done(wait_background_tasks=True)
        if error:
            assert client.send_error.call_args.args[1] == error
            return
        client.send_error.assert_not_called()
        return client.send_result.call_args.args[1]["detection"]

    node.client.execute_service = proxy
    await h.sync_members()
    with patch.object(h.detection, "save", side_effect=OSError):
        try:
            await h.detection.poll()
        except OSError:
            pass
        else:
            raise AssertionError("unverified write acknowledged")
    assert not acks
    with patch.object(notices, "async_create", wraps=notices.async_create) as create:
        await h.detection.poll()
        await h.detection.poll()
        create.assert_called_once()
        _, message, title, notice_id = create.call_args.args
        assert "/withings-local-manager" in message and "71.25" not in message + title
        assert "8101" not in message + title and notice_id == DOMAIN + "_new_user"
    offers = (await manage())["pending"]
    assert len(offers) == 3 and set(offers[0]) == {"at", "kg", "token"}
    assert offers[0]["at"] == sample and offers[0]["kg"] == 71.25
    assert (await manage())["pending"] == offers and acks == [page, page]
    assert 8101 not in h.users() and not h.detection.extra()
    await async_unload_entry(hass, None)
    await async_setup_entry(hass, None)
    runtime = hass.data[DOMAIN]
    h = runtime["history"]
    assert (await manage())["pending"] == offers
    entities = []
    entry = Mock()
    await sensor.async_setup_entry(hass, entry, entities.extend)
    count = len(entities)
    fields = dict(name="New member", details=False, birth_date="1991-04-15",
                  height_cm=170, sex="female", weight_kg=72)
    args = dict(token=offers[0]["token"], data=fields)
    await manage("assign_user", "invalid", **args)
    for bad, code in [({"height_cm": 0}, "invalid"), ({"weight_kg": 201}, "invalid"),
                      ({"birth_date": "2999-01-01"}, "date"), ({"sex":"x"}, "invalid")]:
        await manage("assign_user", code, confirmed=True, token=args["token"], data=fields | bad)
    await manage("assign_user", "stale", token=offers[0]["token"], target="missing", confirmed=True)
    assert len(entities) == count
    result = await manage("assign_user", confirmed=True, **args)
    assert result["linked"][0] == {k:v for k,v in (fields | {"local":True}).items() if k != "details"}
    assert len(entities) == count + 2 and entities[-2].native_value == 71.25
    assert entities[-1].native_value.timestamp() == sample
    assert len(result["pending"]) == 2 and wire[-1].endswith("00001fa50")
    pid = h.users()[8101]
    await manage("assign_user", "stale", confirmed=True, **args)
    await manage("ignore_user", token=offers[1]["token"], confirmed=True)
    with patch.object(h, "save", side_effect=OSError), patch.object(
        notices, "async_dismiss", wraps=notices.async_dismiss
    ) as dismiss:
        await manage("assign_user", "storage", token=offers[2]["token"], target=target, confirmed=True)
        dismiss.assert_called_once_with(hass, notice_id)
    entry.async_on_unload.call_args.args[0]()
    await async_unload_entry(hass, None)
    await async_setup_entry(hass, None)
    runtime = hass.data[DOMAIN]
    h = runtime["history"]
    assert h.data[target]["rows"][str(sample)][0] == 65.5
    assert len(h.data[pid]["rows"]) == 1
    await h.sync_members()
    await h.detection.poll()
    assert not (await manage())["pending"]
    assert h.users()[8103] == target and 8102 not in h.users()
    measurements.extend([[8101, sample, 71.25] + [None]*10,
                         [8101, sample + 1, 71.5] + [None]*10])
    assert await h.pull() and await h.pull() and len(h.data[pid]["rows"]) == 2
    assert json.dumps(runtime["bridge"].data) == before and json.dumps(runtime["state"]) == old_state
    # Existing unassigned drafts use the same local-only backup as manual enrollment.
    draft = dict(runtime["bridge"].data["base"]["profiles"][0],
                 name="Draft", id="9"*32, initials="DFT")
    runtime["state"]["profiles"].append(draft)
    page = json.dumps([[8104, sample+2, 65.5], [8105, sample+3, 74.5]])
    await h.detection.poll()
    offer, other = (await manage())["pending"]
    await manage("assign_user", confirmed=True, target=draft["id"], token=offer["token"])
    assert h.users()[8104] == draft["id"] and h.data[draft["id"]]["rows"][str(sample+2)][0] == 65.5
    assert runtime["bridge"].data["base"]["users"][-1] == {"id":8104,"sn":"DFT"}
    await manage("assign_user", confirmed=True, token=other["token"],
                 data=fields | {"name":"More sensors", "details":True})
    assert wire[-1].endswith("00001fa91")
    roster_before = json.dumps(runtime["bridge"].data["base"])
    page = json.dumps([[8106, sample+4, 71.8]])
    await h.detection.poll()
    view = await manage()
    assert any(p["id"] == pid for p in view["targets"])
    await manage("assign_user", confirmed=True, token=view["pending"][0]["token"], target=pid)
    assert h.users()[8106] == pid and h.data[pid]["rows"][str(sample+4)][0] == 71.8
    assert json.dumps(runtime["bridge"].data["base"]) == roster_before
    assert all(p["id"] != pid for p in runtime["bridge"].data["base"]["profiles"])
    # Read-only edits update HA metrics and all aliases, never the device roster.
    edit = {k:v for k,v in fields.items() if k != "details"}
    edit.update(name="Edited", initials="ED", screens=["weight","heart_rate"])
    view = await manage("edit_reader", target=pid, data=edit)
    assert not view["can_review"] and h.detection.readers()[pid]["name"] == "Edited"
    assert "00001fa51" in wire[-1] and "00001faa1" in wire[-1]
    assert h.users()[8101] == pid and h.data[pid]["rows"][str(sample)][0] == 71.25
    assert json.dumps(runtime["bridge"].data["base"]) == roster_before
    await manage("recheck_users", "invalid")
    retry = await manage("recheck_users", confirmed=True)
    assert retry["ignored"] and retry["rechecking"] and h.detection.unlisted()
    since = h.detection.data["recheck"]["8102"]
    page = json.dumps([[8102, since - 1, 61.5]])
    await h.detection.poll()
    assert h.detection.ignored() and not h.detection.pending()
    page = json.dumps([[8102, since + 1, 62.5]])
    await h.detection.poll()
    await h.detection.poll()
    offer, = (await manage())["pending"]
    assert offer["kg"] == 62.5 and offer["token"] != offers[1]["token"]
    assert not h.detection.ignored() and h.detection.unlisted() and 8102 not in h.users()
    # Managed devices with an incomplete roster must not auto-submit ordinary edits.
    b = runtime["bridge"]
    view = {"status":"ack", "writes":"profiles", "screens_unconfirmed":False, "pair":"idle"}
    b.profile_queue = True
    with patch.dict(b.data, local_only=False), patch.object(b, "handle", AsyncMock(return_value=view)):
        state = {"profiles":b.data["base"]["profiles"]}
        assert not (await b.profile_status(state))["eligible"]
        with patch.object(b, "unlisted_users", None):
            assert "add" in (await b.profile_status(state))["eligible"]
    page = "rejected"
    await h.detection.poll()
    assert not h.detection.enabled
    node.client.execute_service = original
    print("PASS M32/M35 detection, notifications, validation, local alias, ACK, crash, sensors and replay")


async def check_first_run(client, profile, diagnostics):
    with tempfile.TemporaryDirectory() as root:
        hass = HomeAssistant(root)
        hass.http = SimpleNamespace(async_register_static_paths=AsyncMock())
        await async_setup(hass, {})
        await async_setup_entry(hass, None)
        hass.config_entries = Mock()
        address = "02:00:00:00:00:01"
        name = DOMAIN + "/setup"
        handler, schema = hass.data["websocket_api"][name]
        at = int(time.time()) + 1
        result = "waiting"
        row = [123, at, 61.25, 10] + [None] * 9
        wire = []
        requests = []
        key_writes = []

        async def service(_service, args, **kwargs):
            op = args["operation"]
            if op == "history_members":
                wire.append(args["payload_hex"])
            if op == "learn_start":
                requests.append(args["payload_hex"])
            if op == "key_save":
                assert args["ticket"] == address
                key_writes.append(args["payload_hex"])
            reply = {
                "info": f"1|0.15.0|WBS13|1|{address}||learn",
                "scale_status": "1|missing|0|unknown|idle",
                "key_status": "stored" if key_writes else "missing",
                "key_save": "stored",
                "diagnostics": json.dumps(
                    {**diagnostics, "phase": "idle", "queued": 0, "storage": "ram"}
                ),
                "status_v4": "|idle|idle|1|none",
                "history": "[]",
                "history_members": "ok",
                "learn_start": "waiting",
                "learn_read": result,
                "learn_stop": "stopped",
            }[op]
            return SimpleNamespace(
                success=True, response_data=json.dumps({"result": reply})
            )

        node = SimpleNamespace(
            available=True,
            device_info=SimpleNamespace(name="lab"),
            services={1: SimpleNamespace(name="wlm_control")},
            client=SimpleNamespace(execute_service=service),
        )
        hass.config_entries.async_loaded_entries.return_value = [
            SimpleNamespace(data={"noise_psk": "mock"}, runtime_data=node)
        ]

        async def setup(action, error=None, **args):
            client.send_result.reset_mock()
            client.send_error.reset_mock()
            handler(
                hass,
                client,
                schema(
                    dict(
                        type=name,
                        id=1,
                        action=action,
                        revision=hass.data[DOMAIN]["state"]["revision"],
                        **args,
                    )
                ),
            )
            await hass.async_block_till_done(wait_background_tasks=True)
            if error:
                assert client.send_error.call_args.args[1] == error
                return
            client.send_error.assert_not_called()
            return client.send_result.call_args.args[1]

        managed = await setup(
            "learn_yaml", node="lab", address=address, managed_key=True
        )
        assert "allow_key_update: true" in managed and "association_key" not in managed
        guided = await setup("learn_yaml", node="lab", address="", identity="", source="local",
                             managed_key=True, address_from_ha=True)
        upgrade = await setup("learn_yaml", node="lab", address="", identity="", source="local",
                              managed_key=True, address_from_ha=True, allow_takeover=True)
        assert "allow_takeover: true" in upgrade and "allow_takeover" not in guided
        await setup("learn_yaml", "invalid", node="lab", address=address, allow_takeover=True)
        for field in ("address_from_ha: true", "learn_members: true", "allow_pairing: true",
                      "allow_key_update: true", "allow_settings: false", "allow_screens: false"):
            assert field in guided
        assert "user_id:" not in guided and "association_key:" not in guided
        package = await setup(
            "learn_yaml", node="lab", address=address, managed_key=True, shared_proxy=True
        )
        for field in ("wlm_control", "learn_members: true", "!secret lab_wlm_access",
                      "allow_key_update: true", "max_connections: 4", address.upper()):
            assert field in package
        for field in ("api_encryption_key", "wifi:", "esphome:", "esp32:", "ota:",
                      "association_key:", "allow_settings: true", "user_id:"):
            assert field not in package
        cfg = await setup("learn_yaml", node="lab", address=address)
        assert (
            "learn_members: true" in cfg
            and "!secret lab_scale_association_key" in cfg
            and "user_id:" not in cfg
        )
        args = {
            "node": "lab",
            "access": "b" * 64,
            "address": address,
            "confirmed": True,
            "local_only": True,
        }
        await setup(
            "connect", "wrong_scale", **{**args, "address": "02:00:00:00:00:02"}
        )
        assert await setup("connect", **args)
        await async_unload_entry(hass, None)
        await async_setup_entry(hass, None)
        runtime = hass.data[DOMAIN]
        assert runtime["bridge"].data["base"]["profiles"] == []
        device = DOMAIN + "/device"
        request, check = hass.data["websocket_api"][device]
        client.send_result.reset_mock()
        client.send_error.reset_mock()
        request(hass, client, check(dict(type=device, id=1, action="status")))
        await hass.async_block_till_done(wait_background_tasks=True)
        client.send_error.assert_not_called()
        view = client.send_result.call_args.args[1]
        assert view["key_source"] == "missing" and view["scale"]["bond"] == "missing"
        print("PASS M36 first setup, dynamic YAML without addresses or users, key and bond status")
        await check_key(hass, runtime, client, key_writes)
        p = {**profile, "screens": ["weight"]}
        runtime["state"]["profiles"] = [p]
        target = p["id"]
        first = await setup("learn_start", target=target)
        await setup("learn_start", "pending", target=target)
        token = first["token"]
        assert (await setup("learn_read", token=token))["state"] == "waiting"
        result = "guest"
        assert (await setup("learn_read", token=token))["state"] == "guest"
        token = (await setup("learn_start", target=target))["token"]
        result = json.dumps([row])
        assert requests[-1].endswith("0")
        if len(sys.argv) >= 2:
            result = (
                await asyncio.to_thread(
                    subprocess.check_output,
                    [sys.argv[1], "--learn", requests[-1]],
                    text=True,
                    timeout=5,
                )
            ).strip()
            at = json.loads(result)[0][1]
            assert json.loads(result)[0][3:] == [None] * 10
        await setup(
            "learn_confirm", "stale", target=target, token=token, confirmed=True
        )
        assert await setup("learn_read", token=token) == {
            "state": "review",
            "at": at,
            "kg": 61.25,
        }
        await setup(
            "learn_confirm", "stale", target=target, token=token, confirmed=False
        )
        assert not runtime["history"].data
        assert (
            await setup("learn_confirm", target=target, token=token, confirmed=True)
        )["state"] == "saved"
        assert wire == ["0000007b0"]
        assert (await setup("scan"))["verified"][0]["at"] == at
        await setup(
            "learn_confirm", "stale", target=target, token=token, confirmed=True
        )
        await setup("learn_start", "roster", target=target)
        p2 = {
            **p,
            "id": "8" * 32,
            "initials": "NM",
            "name": "Other",
            "screens": ["weight", "fat_mass"],
        }
        runtime["state"]["profiles"].append(p2)
        token = (await setup("learn_start", target=p2["id"]))["token"]
        assert requests[-1].endswith("1")
        second_at = int(requests[-1][:-1]) + 1
        result = json.dumps([[321, second_at, 61.25, 10] + [None] * 9])
        await setup("learn_read", token=token)
        with patch.object(runtime["history"], "save", side_effect=OSError):
            await setup(
                "learn_confirm", "storage", target=p2["id"], token=token, confirmed=True
            )
        assert "first_sample" in runtime["bridge"].data
        await async_unload_entry(hass, None)
        await async_setup_entry(hass, None)
        runtime = hass.data[DOMAIN]
        await runtime["history"].sync_members()
        assert "first_sample" not in runtime["bridge"].data
        assert runtime["history"].data[p2["id"]]["rows"][str(second_at)][1] == 10
        assert wire[-1] == "0000007b0000001411"
        doc = await setup("export")
        assert doc["format"] == "withings-local-mapping/1" and "access" not in doc
        await setup("yaml", "disabled", address=address)
        await async_unload_entry(hass, None)
        await async_setup_entry(hass, None)
        assert (
            hass.data[DOMAIN]["history"].data[target]["rows"][str(at)]
            == [61.25] + [None] * 10
        )
        assert await setup("export") == doc
        await check_detection(hass, client, node, target, wire)
        await async_unload_entry(hass, None)
        with tempfile.TemporaryDirectory() as restored:
            hass = HomeAssistant(restored)
            hass.http = SimpleNamespace(async_register_static_paths=AsyncMock())
            await async_setup(hass, {})
            await async_setup_entry(hass, None)
            hass.config_entries = Mock()
            hass.config_entries.async_loaded_entries.return_value = [
                SimpleNamespace(data={"noise_psk": "mock"}, runtime_data=node)
            ]
            handler, schema = hass.data["websocket_api"][name]
            await setup(
                "connect",
                "wrong_scale",
                document={**doc, "address": "02:00:00:00:00:02"},
                **args,
            )
            assert await setup("connect", document=doc, **args)
            await async_unload_entry(hass, None)
            await async_setup_entry(hass, None)
            assert (
                await setup("export") == doc and not hass.data[DOMAIN]["history"].data
            )
            restored_history = hass.data[DOMAIN]["history"]
            unverified = set(restored_history.detection.unverified())
            assert unverified == {p["id"] for p in doc["base"]["profiles"]}
            restored_history.detection.enabled = restored_history.detection.checked = True
            try:
                restored_history.detection.adoption(doc["base"]["profiles"])
            except Invalid as exc:
                assert str(exc) == "incomplete"
            else:
                raise AssertionError("An imported mapping is not a verified observation")
            page38 = json.dumps([[123,int(time.time()),70] + [None]*10])
            with patch.object(restored_history.bridge, "call", AsyncMock(side_effect=[
                f"1|0.15.0|WBS13|1|{address}||learn",page38,"ok","[]"
            ])):
                assert await restored_history.pull()
            assert set(restored_history.detection.unverified()) == unverified - {target}
            await async_unload_entry(hass, None)
        print(
            "PASS M13 fresh HA, explicit confirmation, duplicate guard, masking, interrupted save and mapping restore"
        )


async def check_setup(client, base, diagnostics):
    with tempfile.TemporaryDirectory() as root:
        hass = HomeAssistant(root)
        hass.http = SimpleNamespace(async_register_static_paths=AsyncMock())
        assert await async_setup(hass, {})
        assert await async_setup_entry(hass, None)
        name = DOMAIN + "/setup"
        handler, schema = hass.data["websocket_api"][name]
        hass.config_entries = Mock()
        operations = []
        status_report = "1|saved|1311|installed|idle"
        nearby = "1|ok"
        route = "2/02:00:00:00:00:02/02:00:00:00:00:33/"
        second_bound = False
        managed = False
        busy_unlink = False
        job = ["", "idle"]
        second_page = "[]"
        device_info = "1|0.12.0|WBS13|1|02:00:00:00:00:01||123"
        response_info = device_info
        queued = 0

        async def service(_service, args, **_kwargs):
            nonlocal second_bound, second_page, managed
            op = args["operation"]
            operations.append(op)
            if op.startswith(route):
                verb = op[len(route):]
                if verb == "manage":
                    managed = True
                if verb == "unlink" and not busy_unlink:
                    managed = second_bound = False
                if verb == "bind_target":
                    assert route == "2/" + args["ticket"] + "/" + args["payload_hex"] + "/"
                    second_bound = True
                if verb == "history_ack":
                    assert second_page != "[]" and args["payload_hex"] == second_page
                    second_page = "[]"
                if verb in ("profiles", "screens"):
                    prior, wire = args["payload_hex"].split("|")
                    assert prior == job[0] and managed
                    assert wire.startswith("01010d" if verb == "profiles" else "01050c")
                    job[:] = [args["ticket"], "profiles_queued" if verb == "profiles" else "queued"]
                addresses = route[2:-1].replace("/", "|") if second_bound else "pending|"
                result = {
                    "info": f"1|0.15.0|WBS13|1|{addresses}|learn",
                    "bind_target": "ok",
                    "status_v4": "|".join(job) + "|idle|1|" + ("profiles" if managed else "none"),
                    "profiles": "|".join(job) + "|idle",
                    "screens": "|".join(job) + "|idle",
                    "rights": "profiles", "manage": "ok",
                    "unlink": "busy" if busy_unlink else "ok",
                    "diagnostics": json.dumps({**diagnostics, "queued": 0}),
                    "history": second_page,
                    "history_ack": "ok",
                    "history_members": "ok",
                    "scale_status": status_report,
                }[verb]
                assert args["access_code"] == "b" * 64
                return SimpleNamespace(success=True, response_data=json.dumps({"result": result}))
            result = {
                "info": response_info,
                "slots": "2",
                "scale_status": status_report,
                "nearby": nearby,
                "diagnostics": json.dumps({**diagnostics, "queued": queued}),
                "status_v4": "|idle|idle|1|profiles",
                "inspect_start": "|idle|pairing",
                "inspect_status": "|idle|factory",
                "inspect_pin": "|idle|verifying",
                "inspect_stop": "|idle|pair_cancelled",
                "history": "[]",
                "history_members": "ok",
            }[op]
            if op.startswith("inspect_"):
                assert args["ticket"] == "02:00:00:00:00:01"
                assert args["payload_hex"] == ("001234" if op == "inspect_pin" else "")
            if op == "history_members":
                assert args["payload_hex"] == "0000007b1"
            if args["access_code"] != "b" * 64:
                result = "denied"
            return SimpleNamespace(
                success=True, response_data=json.dumps({"result": result})
            )

        node = SimpleNamespace(
            available=True,
            device_info=SimpleNamespace(name="lab"),
            services={1: SimpleNamespace(name="wlm_control")},
            client=SimpleNamespace(execute_service=service),
        )
        hass.config_entries.async_loaded_entries.return_value = [
            SimpleNamespace(data={"noise_psk": "mock"}, runtime_data=node),
            SimpleNamespace(data={}, runtime_data=node),
        ]

        async def setup(action, error=None, **args):
            client.send_result.reset_mock()
            client.send_error.reset_mock()
            handler(hass, client, schema(dict(type=name, id=1, action=action, **args)))
            await hass.async_block_till_done(wait_background_tasks=True)
            if error:
                assert client.send_error.call_args.args[1] == error
                return None
            client.send_error.assert_not_called()
            return client.send_result.call_args.args[1]

        client.user.is_admin = False
        try:
            await setup("scan")
        except Unauthorized:
            pass
        else:
            raise AssertionError("Setup accessible to non-admin")
        client.user.is_admin = True
        assert (await setup("scan"))["nodes"] == ["lab"]
        mac = "02:00:00:00:00:01"
        lab = {"node": "lab", "address": mac}
        inspection = await setup("inspect_yaml", **lab)
        assert "inspect_only: true" in inspection and "ref: v0.16.0" in inspection
        assert all(
            k not in inspection
            for k in (
                "association_key",
                "members:",
                "user_id:",
                "allow_pairing",
                "store_history",
            )
        )
        lab["access"] = "b" * 64
        await setup("inspect_start", "invalid", **lab)
        await setup("inspect_pin", "pin", pin="123", **lab)
        assert not operations
        assert await setup("inspect_start", confirmed=True, **lab) == "pairing"
        assert await setup("inspect_pin", pin="001234", **lab) == "verifying"
        assert await setup("inspect_status", **lab) == "factory"
        assert await setup("inspect_stop", **lab) == "pair_cancelled"
        assert not hass.data[DOMAIN]["bridge"]
        assert operations == [
            "inspect_start",
            "inspect_pin",
            "inspect_status",
            "inspect_stop",
        ]
        operations.clear()
        infos = [
            SimpleNamespace(
                address=mac,
                rssi=-50,
                service_uuids=["00000020-5749-5448-0010-000000000000"],
            ),
            SimpleNamespace(address="02:00:00:00:00:02", rssi=-40, service_uuids=[]),
        ]
        assert candidates(infos) == [
            {"address": mac, "rssi": -50, "identity": None, "age": None}
        ]
        infos[0].service_uuids = ["00000020-5749-5448-0010-020000000099"]
        identity = candidates(infos)[0]["identity"]
        assert identity == "02:00:00:00:00:99"
        infos[0].time = time.monotonic() - 15
        duplicate = SimpleNamespace(
            address=mac,
            rssi=-48,
            time=time.monotonic(),
            service_uuids=infos[0].service_uuids,
        )
        combined = candidates([duplicate, *infos])
        assert (
            len(combined) == 1 and combined[0]["rssi"] == -48 and combined[0]["age"] < 2
        )
        duplicate.service_uuids = ["00000020-5749-5448-0010-000000000000"]
        assert candidates([duplicate, *infos])[0]["age"] >= 15
        assert candidates([*infos, duplicate])[0]["age"] >= 15
        duplicate.service_uuids = ["00000020-5749-5448-0010-020000000088"]
        assert candidates([duplicate, *infos])[0]["conflict"]
        assert await setup("discover") is None
        radio = {"node": "lab", "access": "b" * 64}
        assert await setup("discover_proxy", **radio, start=True) == []
        await setup("discover_proxy", "proxy", node="lab", access="a" * 64)
        await setup("discover_proxy", "proxy", node="other", access=radio["access"])
        other = "02:00:00:00:00:02"
        second = "02:00:00:00:00:33"
        first = f"1|ok|{mac},{identity},-46,3"
        nearby = first + f"|{other},{second},-60,1|{mac},{identity},-52,1"
        found = await setup("discover_proxy", **radio)
        assert [(d["node"], d["identity"]) for d in found] == [
            ("lab", identity), ("lab", second)
        ]
        for conflict in (f"{mac},{second}", f"{other},{identity}"):
            nearby = first + f"|{conflict},-53,1"
            found = await setup("discover_proxy", **radio)
            assert len(found) == 2 and all(d["conflict"] for d in found)
        for nearby, error in (
            ("rejected", "scan_unsupported"), ("1|full", "scan_full"),
            ("2|ok", "proxy"), (first + "00", "proxy"), (first + "|bad", "proxy"),
            (first.replace(identity, "00:00:00:00:00:00"), "wrong_scale"),
        ):
            await setup("discover_proxy", error, **radio)
        assert set(operations) == {"nearby"}
        operations.clear()
        print("PASS M27 encrypted proxy scan, multiple scales, conflicts and old firmware")
        doc = {"format": ROSTER, "base": base, "archive": {}}
        await setup("yaml", "wrong_scale", address="AA:BB:CC:DD:EE:FF", document=doc)
        await setup(
            "learn_yaml",
            "wrong_scale",
            address=mac,
            identity="FF:FF:FF:FF:FF:FF",
            node="lab",
        )
        generated = await setup(
            "learn_yaml", address=mac, identity=identity, node="new-node"
        )
        assert (
            f'device_address: "{identity}"' in generated
            and f'mac_address: "{mac}"' in generated
        )
        assert "learn_members: true" in generated
        dynamic = await setup(
            "learn_yaml", address=mac, identity=identity, node="new-node",
            managed_key=True, source="local", shared_proxy=True, address_from_ha=True,
        )
        assert mac not in dynamic and identity not in dynamic
        assert 'mac_address: "00:00:00:00:00:00"' in dynamic
        assert "address_from_ha: true" in dynamic and "device_address:" not in dynamic
        assert dynamic == await setup(
            "learn_yaml", address="", node="new-node", managed_key=True,
            source="local", shared_proxy=True, address_from_ha=True,
        )
        for shared in (False, True):
            published = await setup(
                "learn_yaml", address="", node="new-node", managed_key=True,
                source="github", address_from_ha=True, shared_proxy=shared, allow_takeover=True,
            )
            for field in ("ref: v0.16.0", "path: esphome/components", "allow_takeover: true",
                          "address_from_ha: true", "learn_members: true", "allow_key_update: true"):
                assert field in published
            assert ("api_encryption_key" in published) != shared
            assert "allow_settings: true" not in published and "user_id:" not in published
        for use_key, dynamic_address in ((False, True), (True, False)):
            await setup(
                "learn_yaml", "invalid", address=mac, node="new-node", source="github",
                managed_key=use_key, address_from_ha=dynamic_address, allow_takeover=True,
            )
        alternate = await setup(
            "yaml", address=mac, identity=identity, pairing=True, document=doc
        )
        assert identity in alternate and "allow_pairing: true" in alternate
        config = await setup("yaml", address=mac, document=doc)
        managed_yaml = await setup("yaml", address=mac, document=doc, managed_key=True)
        assert "allow_key_update: true" in managed_yaml and "association_key" not in managed_yaml
        assert "ref: v0.16.0" in config and "path: esphome/components" in config
        assert "allow_settings: false" in config and "allow_screens: false" in config
        limited = await setup(
            "yaml",
            address=mac,
            document=doc,
            source="local",
            writes="screens",
            flash=True,
        )
        assert (
            "type: local" in limited
            and "allow_screens: true" in limited
            and "allow_settings: false" in limited
        )
        assert "persist_history: true" in limited
        await setup("yaml", "invalid", address=mac, document=doc, node="bad\nname")
        assert (
            "allow_pairing: false" in config
            and mac in config
            and "!secret wlm_access" in config
        )
        await setup("yaml", "invalid", address="bad", document=doc)
        args = {
            "revision": hass.data[DOMAIN]["state"]["revision"],
            "document": doc,
            "node": "lab",
            "confirmed": True,
        }
        await setup("connect", "proxy", access="a" * 64, **args)
        assert not hass.data[DOMAIN]["state"]["profiles"]
        assert await setup("connect", access="b" * 64, **args)
        assert operations == ["info", "info", "status_v4", "history"]
        assert await async_unload_entry(hass, None)
        tasks = []
        entry = SimpleNamespace(
            async_create_background_task=lambda h, c, n: tasks.append(
                asyncio.create_task(c)
            )
        )
        hass.config_entries.async_forward_entry_setups = AsyncMock()
        hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)
        assert await async_setup_entry(hass, entry)
        await asyncio.gather(*tasks)
        hass.config_entries.async_forward_entry_setups.assert_awaited_once_with(
            entry, ["sensor"]
        )
        assert hass.data[DOMAIN]["history"].routes
        assert operations[-2:] == ["history_members", "history"]
        assert await setup("export") == doc
        snapshot = await setup("scan")
        assert snapshot["linked"] == "lab" and snapshot["scale"] is None
        response_info = device_info.replace("0.12.0", "0.13.0")
        operations.clear()
        assert (await setup("scan"))["scale"] == {
            "bond": "saved",
            "firmware": 1311,
            "installation": "installed",
            "pair": "idle",
        }
        assert operations == ["info", "scale_status"]
        nearby = first
        assert (await setup("discover_proxy", node="lab", start=True))[0]["identity"] == identity
        await setup("discover_proxy", "proxy", node="other")
        await setup("discover_proxy", "proxy", **radio)
        assert operations == ["info", "scale_status", "nearby"]
        status_report = "1|missing|0|unknown|pair_failed"
        assert (await setup("scan"))["scale"]["firmware"] is None
        status_report = "1|saved|0|installed|idle"
        assert (await setup("scan"))["scale"] == {"error": "invalid"}
        response_info = device_info
        print(
            "PASS M15 read-only scale metadata, legacy proxy, discovery and both addresses"
        )
        await setup(
            "inspect_start",
            "wrong_scale",
            node="second",
            address=mac,
            confirmed=True,
            access="b" * 64,
        )
        await setup("inspect_yaml", "wrong_scale", node="lab", address=identity)
        await setup("connect", "stale", access="b" * 64, **args)
        # A migration may never issue a BLE command, a history ACK or a draft edit.
        original = hass.data[DOMAIN]["bridge"]
        history = hass.data[DOMAIN]["history"]
        operations.clear()
        ticket = (await setup("verify_start"))["token"]
        await setup("verify_read", "stale", token="bad")
        check = hass.data[DOMAIN]["reading_check"]
        ts = check["since"] + 1
        row = [123, ts, 73] + [None] * 10
        profile = base["profiles"][0]["id"]
        await history.save(merge({}, [row], {123: profile}))
        assert (await setup("verify_read", token=ticket))["state"] == "waiting"
        assert not operations
        with patch.object(
            original, "call", AsyncMock(side_effect=[json.dumps([row]), "ok"])
        ):
            assert await history.pull()
        assert not history.receipts
        assert (await setup("verify_read", token=ticket))["state"] == "waiting"
        guest = [0, ts, 50] + [None] * 10
        with patch.object(
            original, "call", AsyncMock(side_effect=[json.dumps([guest]), "ok"])
        ):
            assert await history.pull()
        assert (await setup("verify_read", token=ticket))["state"] == "guest"
        row[1] += 1
        old = [123, ts - 100, 72] + [None] * 10
        with patch.object(
            original, "call", AsyncMock(side_effect=[json.dumps([row, old]), "ok"])
        ):
            assert await history.pull()
        history.data[profile]["excluded"] = [ts + 1]
        assert (await setup("verify_read", token=ticket))["state"] != "received"
        history.data[profile]["excluded"] = []
        assert (await setup("verify_read", token=ticket)) == {
            "state": "received",
            "readings": [{"name": base["profiles"][0]["name"], "at": ts + 1}],
        }
        await setup("verify_read", "stale", token=ticket)
        ticket = (await setup("verify_start"))["token"]
        check = hass.data[DOMAIN]["reading_check"]
        check["start"] -= 301
        assert (await setup("verify_read", token=ticket))["state"] == "expired"
        assert not operations
        print(
            "PASS M15 fresh transfer, restore, duplicates, guest, old backlog, exclusion and timeout"
        )
        await history.save(
            merge(
                {},
                [[123, 1700000000, 73] + [None] * 10],
                {123: base["profiles"][0]["id"]},
            )
        )
        revision = hass.data[DOMAIN]["state"]["revision"]
        other = SimpleNamespace(
            available=True,
            device_info=SimpleNamespace(name="new-node"),
            services=node.services,
            client=node.client,
        )
        hass.config_entries.async_loaded_entries.return_value.append(
            SimpleNamespace(data={"noise_psk": "mock"}, runtime_data=other)
        )
        new = {
            "node": "new-node",
            "access": "b" * 64,
            "revision": revision,
            "address": mac,
        }
        operations.clear()
        config = await setup("yaml", node="new-node", writes="profiles", address=mac)
        assert "allow_settings: true" in config and "user_id: 123" in config
        managed_config = await setup(
            "yaml", node="new-node", writes="profiles", address=mac,
            source="github", managed_key=True, address_from_ha=True, flash=True,
        )
        assert "ref: v0.16.0" in managed_config
        assert "managed_members: true" in managed_config and "persist_history: true" in managed_config
        assert "user_id:" not in managed_config and "member_1_" not in managed_config and mac not in managed_config
        for response_info, reason in (
            ("rejected", "incompatible"),
            ("9" + device_info[1:], "incompatible"),
            (device_info.replace("||123", "||777"), "roster"),
            (device_info.replace(mac, "02:00:00:00:00:02"), "wrong_scale"),
        ):
            await setup("preview_proxy", reason, **new)
        response_info = device_info
        original.data["pending"] = {"ticket": "busy"}
        await setup("preview_proxy", "pending", **new)
        original.data["pending"] = None
        queued = 1
        await setup("preview_proxy", "busy_proxy", **new)
        queued = 0
        preview = await setup("preview_proxy", **new)
        assert "access" not in preview and "users" not in preview
        apply = {
            **new,
            "token": preview["token"],
            "confirmed": True,
            "disconnected": True,
        }
        await setup("replace_proxy", "old_online", **apply)
        node.available = False
        await setup("replace_proxy", "stale", **apply)
        assert original.data["node"] == "lab"
        apply["token"] = (await setup("preview_proxy", **new))["token"]
        with patch.object(type(original.store), "async_save", AsyncMock()):
            await setup("replace_proxy", "storage", **apply)
        assert original.data["node"] == "lab"
        apply["token"] = (await setup("preview_proxy", **new))["token"]
        entry.entry_id = "entry-test"
        hass.config_entries.async_reload = AsyncMock(return_value=True)
        assert await setup("replace_proxy", **apply)
        hass.config_entries.async_reload.assert_awaited_once_with(entry.entry_id)
        assert original.data["node"] == "new-node" and original.data["native_sensors"]
        assert (
            await setup("export") == doc
            and await history.store.async_load() == history.data
        )
        assert set(operations) <= {"info", "diagnostics", "history", "status_v4"}
        print(
            "PASS M11 wrong protocol, permissions, roster mismatch, busy, offline, storage, replay and replacement"
        )
        assert await async_unload_entry(hass, entry)
        hass.config_entries.async_unload_platforms.assert_awaited_once_with(
            entry, ["sensor"]
        )
        assert await async_setup_entry(hass, None)
        assert hass.data[DOMAIN]["bridge"].data["node"] == "new-node"
        assert hass.data[DOMAIN]["history"].data == history.data
        root_runtime = hass.data[DOMAIN]
        primary = root_runtime["bridge"]
        response_info = f"1|0.15.0|WBS13|1|{mac}|{identity}|123"
        await primary.commit(dict(primary.data, scale_identity=identity))
        assert (await setup("scan", include_slots=True))["can_add_second"]
        add = dict(node="new-node", revision=root_runtime["state"]["revision"],
                   address="02:00:00:00:00:02", identity="02:00:00:00:00:33", confirmed=True)
        nearby = "1|ok"
        await setup("add_second", "stale", **add)
        await setup("add_second", "wrong_scale", **dict(add, identity=identity))
        await setup("add_second", "invalid", **dict(add, confirmed=False))
        assert not second_bound
        nearby = "1|ok|" + add["address"] + "," + add["identity"] + ",-65,1"
        assert await setup("add_second", **add) == add["identity"]
        assert second_bound
        await async_unload_entry(hass, None)
        second_bound = False
        await async_setup_entry(hass, None)
        second_runtime = hass.data[DOMAIN]["second"]
        await setup("scan", "offline", scale=identity)
        await setup("preview_proxy", "disabled", **new)
        await setup("replace_proxy", "disabled", scale=add["identity"])
        result = await setup("scan", scale=add["identity"])
        assert second_bound and result["identity"] == add["identity"] and result["local_only"]
        other_bridge = second_runtime["bridge"]
        assert "access" not in other_bridge.data and not second_runtime["state"]["profiles"]
        await other_bridge.commit(dict(other_bridge.data, base=base))
        other_history = second_runtime["history"]
        second_page = json.dumps([[123, 1700000000, 62] + [None] * 10])
        await other_history.sync_members()
        assert await other_history.pull()
        assert other_history.data[profile]["rows"]["1700000000"][0] == 62
        assert hass.data[DOMAIN]["history"].data[profile]["rows"]["1700000000"][0] == 73
        second_page = json.dumps([[123, 1700000000]+[None]*5+[91]+[None]*5])
        assert await other_history.pull()
        assert other_history.data[profile]["rows"]["1700000000"][5] == 91
        assert hass.data[DOMAIN]["history"].data[profile]["rows"]["1700000000"][5] != 91
        assert other_history.last_added == 0
        sensors = []
        await sensor.async_setup_entry(hass, Mock(), sensors.extend)
        assert len({s.unique_id for s in sensors}) == len(sensors) > 2
        await async_unload_entry(hass, None)
        await async_setup_entry(hass, None)
        assert hass.data[DOMAIN]["second"]["history"].data == other_history.data
        assert hass.data[DOMAIN]["history"].data == history.data
        print("PASS M28 second target, restart, sensor IDs, duplicate user and timestamp isolation")
        runtime = hass.data[DOMAIN]
        second = runtime["second"]
        params = dict(scale=add["identity"], identity=add["identity"], address=add["address"],
                      revision=second["state"]["revision"], confirmed=True)
        full_user = dict(base["users"][0], fn="Example", ht=1.75, wt=70, sx=0, bd=315532800)
        document = dict(doc, identity=add["identity"], address=add["address"],
                        base=dict(base, users=[full_user]))
        await setup("manage_second", "roster", document=doc, **params)
        await setup("manage_second", "wrong_scale", document=dict(document, identity=identity), **params)
        await setup("manage_second", "roster", document=dict(document, format="withings-local-mapping/1"), **params)
        await setup("manage_second", "invalid", document=document, **dict(params, confirmed=False))
        # Simulate the same local sensor + history originating from automatic
        # detection. The backup has a different HA ID and real scale initials.
        await second["bridge"].commit(dict(second["bridge"].data, base={"profiles": [], "users": []}))
        detection = second["history"].detection
        local = dict(base["profiles"][0], initials="TMP")
        await detection.save({"identity": add["identity"], "since": 1700000000,
                              "links": {"123": {"profile": local}}, "pending": {}, "ignored": []})
        imported = dict(document, base=dict(document["base"], profiles=[
            dict(base["profiles"][0], id="9" * 32)
        ]))
        await setup("manage_second", "wrong_scale", document=dict(imported, identity="", address=""), **params)
        missing = dict(imported, base=dict(imported["base"], users=[dict(full_user, id=900)]))
        await setup("manage_second", "roster", document=missing, **params)
        assert await setup("manage_second", document=imported, **params)
        assert not managed
        await async_unload_entry(hass, None)
        await async_setup_entry(hass, None)
        runtime = hass.data[DOMAIN]
        second = runtime["second"]
        assert second["state"]["profiles"] == base["profiles"]
        assert (await second["bridge"].permissions())[2] == "profiles"
        assert managed and await setup("export", scale=add["identity"]) == document
        assert second["history"].data == other_history.data
        assert second["history"].users()[123] == profile
        after = []
        await sensor.async_setup_entry(hass, Mock(), after.extend)
        assert {s.unique_id for s in sensors} == {s.unique_id for s in after}
        print("PASS M40 secondary detected user keeps sensor IDs and history after takeover")
        params["revision"] = second["state"]["revision"]
        node.available = True
        move = dict(new, node="lab", identity=add["identity"], revision=runtime["state"]["revision"])
        await setup("preview_proxy", "disabled", **dict(move, identity=identity))
        second_page = "[[123]]"
        await setup("preview_proxy", "busy_proxy", **move)
        await setup("unlink_second", "busy_proxy", **params)
        second_page = "[]"
        move_preview = await setup("preview_proxy", **move)
        assert move_preview["second"]["identity"] == add["identity"]
        assert move_preview["second"]["writes"] == "profiles"
        move.update(confirmed=True, disconnected=True, token=move_preview["token"])
        await setup("replace_proxy", "old_online", **move)
        move["token"] = (await setup("preview_proxy", **move))["token"]
        other.available = False
        assert await setup("replace_proxy", **move)
        await async_unload_entry(hass, None)
        await async_setup_entry(hass, None)
        runtime = hass.data[DOMAIN]
        assert runtime["bridge"].data["node"] == runtime["second"]["bridge"].data["node"] == "lab"
        assert runtime["second"]["history"].data == other_history.data
        assert runtime["history"].data == history.data
        busy_unlink = True
        await setup("unlink_second", "busy_proxy", **params)
        assert second_bound
        busy_unlink = False
        await setup("unlink_second", "stale", **dict(params, revision="stale"))
        assert await setup("unlink_second", **params)
        assert not second_bound
        await async_unload_entry(hass, None)
        await async_setup_entry(hass, None)
        assert "second" not in hass.data[DOMAIN]
        assert hass.data[DOMAIN]["history"].data == history.data
        assert await setup("add_second", **dict(add, node="lab")) == add["identity"]
        await async_unload_entry(hass, None)
        await async_setup_entry(hass, None)
        second = hass.data[DOMAIN]["second"]
        assert second["history"].data == other_history.data
        assert second["state"]["profiles"] == base["profiles"]
        assert (await second["bridge"].permissions())[2] == "profiles"
        print("PASS M28 full roster, both queues, shared replacement, unlink and relink")
        managed_bridge = second["bridge"]
        draft = dict(second["state"])
        for verb, change in (
            ("profiles", {"weight_kg": base["profiles"][0]["weight_kg"] + 1}),
            ("screens", {"screens": ["weight", "muscle_mass"]}),
        ):
            draft["profiles"] = [dict(draft["profiles"][0], **change)]
            operations.clear()
            await managed_bridge.queue_save(draft)
            assert route + verb in operations and all(op.startswith(route) for op in operations)
            assert managed_bridge.data["pending"]["ticket"] == job[0]
            assert not hass.data[DOMAIN]["bridge"].data["pending"]
            await setup("unlink_second", "pending", **params)
            job[1] = "ack"
            await managed_bridge.refresh()
            assert managed_bridge.data["base"]["profiles"] == draft["profiles"]
            assert hass.data[DOMAIN]["bridge"].data["base"] == base
        print("PASS M28 secondary profile and screen edits, ACK and unlink guard")
        await check_people(hass, client)
        assert await async_unload_entry(hass, None)
        print(
            "PASS M10 admin setup, BLE candidates, YAML, proxy access, reload, secret-free backup and relink guard"
        )


async def check_people(hass, client):
    async def ws(route="people", error=None, **args):
        name = DOMAIN + "/" + route
        handler, schema = hass.data["websocket_api"][name]
        client.send_result.reset_mock()
        client.send_error.reset_mock()
        message = dict(id=1, type=name, **args)
        handler(hass, client, schema(message) if callable(schema) else message)
        await hass.async_block_till_done(wait_background_tasks=True)
        if error:
            assert client.send_error.call_args.args[1] == error
            return
        client.send_error.assert_not_called()
        return client.send_result.call_args.args[1]

    root = hass.data[DOMAIN]
    second = root["second"]
    client.user.is_admin = False
    try:
        await ws(action="list")
        raise AssertionError("Non-admin could view DOB")
    except Unauthorized:
        pass
    client.user.is_admin = True
    client.user.permissions.check_entity.return_value = True
    assert not (await ws(action="list"))["candidates"]
    a = dict(root["bridge"].data["base"]["profiles"][0],
             name="Eva Nová", birth_date="1980-03-02")
    b = dict(a, name="EVA  NOVÁ", id="b"*32, initials="EV", height_cm=175, screens=["weight"])
    at = int(time.time()) - 100
    pair = [a["id"], b["id"]]
    for r, p, uid, kg in ((root,a,123,71),(second,b,456,72)):
        base = {"profiles":[p], "users":[dict(id=uid,sn=p["initials"])]}
        await r["bridge"].commit(dict(r["bridge"].data,base=base,archive={}))
        r["state"] = dict(r["state"],profiles=[p])
        await r["store"].async_save(r["state"])
        await r["history"].save(merge({}, [[uid,at,kg]+[None]*10], {uid:p["id"]}))
    view = await ws(action="list")
    assert view["candidates"] == [pair] and not view["people"]
    invite = dict(action="link", profiles=pair, revision=view["revision"], confirmed=True)
    await ws(error="invalid", **dict(invite, confirmed=False))
    for change in (dict(name="Eve"), dict(birth_date="1981-03-02"), dict(birth_date="")):
        second["bridge"].data["base"]["profiles"][0] = dict(b, **change)
        assert not (await ws(action="list"))["candidates"]
        await ws(error="stale", **invite)
    second["bridge"].data["base"]["profiles"][0] = b
    await ws(error="stale", **invite)
    invite["revision"] = (await ws(action="list"))["revision"]
    sensors = []
    await sensor.async_setup_entry(hass, Mock(), sensors.extend)
    view = await ws(**invite)
    await ws(error="stale", **invite)
    assert len(view["people"]) == 1 and not view["candidates"]
    key = view["people"][0]["id"]
    joint = await ws(action="readings", person=key)
    assert {r["origin"] for r in joint["rows"] if r["pulse"]} == {1, 2}
    weight = next(s for s in sensors if s.unique_id == f"person_{key}_weight")
    assert weight.native_value == 71 and weight.extra_state_attributes["scale_number"] == 1
    entity = "sensor.shared_weight"
    weight.entity_id = entity
    weight.async_write_ha_state = Mock()
    weight.attached = True
    weight.bind()
    for i, r in enumerate((root, second)):
        r["history"].sensors[pair[i]] = {"weight":f"sensor.raw_{i}"}
    profiles = await ws("profiles")
    assert profiles == [{"name":a["name"],"weight":entity}]
    ledger = await ws("history", entity_id=entity)
    assert len(ledger["entries"]) == 2 and ledger["rows"][0][1] == 71
    assert {row[3] for row in ledger["entries"]} == {1,2}
    await ws("history", "history", entity_id=entity, at=at, exclude=True)
    await ws("history", "history", entity_id=entity, at=at, exclude=True, origin=1, person="wrong")
    client.user.is_admin = False
    await ws("history", "unauthorized", entity_id=entity, at=at, exclude=True, origin=2)
    client.user.is_admin = True
    await ws("history", entity_id=entity, at=at, exclude=True, origin=1, person=key)
    assert weight.native_value == 72 and weight.extra_state_attributes["scale_number"] == 2
    assert at not in second["history"].data[b["id"]].get("excluded", [])
    await root["history"].save(merge(root["history"].data, [[123,at+10,73]+[None]*10], {123:a["id"]}))
    assert weight.native_value == 73
    assert (await ws(action="readings",person=key))["total"] == 3
    edited = dict(name="Eva",birth_date=a["birth_date"],sex="female",height_cm=176,weight_kg=72)
    view = await ws(action="edit",person=key,confirmed=True,revision=view["revision"],fields=edited)
    view = await ws(action="draft",person=key,origin=2,confirmed=True,revision=view["revision"])
    assert view["people"][0]["status"][1] == "prepared"
    assert second["state"]["profiles"][0] == dict(b, **edited)
    assert second["state"]["review_required"] and root["state"]["profiles"] == [a]
    assert not second["bridge"].data["pending"]
    weight.attached = False
    await async_unload_entry(hass,None)
    await async_setup_entry(hass,None)
    view = await ws(action="list")
    assert view["people"][0]["id"] == key and view["people"][0]["name"] == "Eva"
    assert (await ws(action="readings",person=key))["total"] == 3
    root = hass.data[DOMAIN]
    root["second"]["bridge"].data["base"]["users"][0]["id"] = 789
    assert not (await ws(action="list"))["people"]
    root["second"]["bridge"].data["base"]["users"][0]["id"] = 456
    view = await ws(action="list")
    view = await ws(action="unlink",confirmed=True,revision=view["revision"],person=key)
    assert not view["people"] and view["candidates"] == [pair]
    assert len(root["history"].data[a["id"]]["rows"]) == 2
    assert len(root["second"]["history"].data[b["id"]]["rows"]) == 1
    print("PASS M29 names and DOB, manual confirmation, source-aware history, sensor, draft, reload and unlink")


async def check_library(hass, client, history, original, at):
    async def ws(route, error=None, **args):
        name = DOMAIN + "/" + route
        handler, schema = hass.data["websocket_api"][name]
        client.send_result.reset_mock()
        client.send_error.reset_mock()
        message = dict(id=1, type=name, **args)
        handler(hass, client, schema(message) if callable(schema) else message)
        await hass.async_block_till_done(wait_background_tasks=True)
        if error:
            assert client.send_error.call_args.args[1] == error
            return None
        client.send_error.assert_not_called()
        return client.send_result.call_args.args[1]

    client.user.permissions.check_entity.return_value = False
    assert await ws("profiles") == []
    client.user.permissions.check_entity.return_value = True
    assert (await ws("profiles"))[0]["weight"] == "sensor.test_weight"
    await history.save(
        merge(history.data, [[0, at - 600, 61, 23] + [None] * 9], {0: "guest"})
    )
    view = await ws("records", action="list")
    assert view["guests"] == 1
    args = {
        "action": "move",
        "at": at - 600,
        "target": original["id"],
        "revision": view["revision"],
        "confirmed": True,
    }
    moved = await ws("records", **args)
    assert moved["guests"] == 0 and at - 600 in history.view("guest", True)["moved"]
    assert any(r[0] == at - 600 for r in history.view(original["id"], True)["rows"])
    await ws("records", "stale", **args)
    backup = await ws("records", action="export")
    assert backup["data"]["guest"]["rows"][str(at - 600)][1] is None
    await history.save({})
    result = await ws(
        "records",
        action="restore",
        document=backup,
        revision=history.revision,
        confirmed=True,
    )
    assert result["added"] > 50 and result["guests"] == 0
    args.update(revision=result["revision"], target="")
    assert (await ws("records", **args))["guests"] == 1
    assert not any(r[0] == at - 600 for r in history.view(original["id"], True)["rows"])
    entities = []
    entry = Mock()
    await sensor.async_setup_entry(hass, entry, entities.extend)
    assert not entities
    profiles = history.bridge.data["base"]["profiles"]
    profiles.append(dict(original, id="a" * 32, screens=["weight"]))
    history.notify()
    assert len(entities) == 2
    profiles[-1]["screens"].append("heart_rate")
    history.notify()
    assert len(entities) == 10
    weight = entities[0]
    weight.hass = hass
    weight.entity_id = "sensor.dynamic"
    weight.async_write_ha_state = Mock()
    await weight.async_added_to_hass()
    args.update(revision=history.revision, target="a" * 32)
    await ws("records", **args)
    assert (
        weight.native_value == 61 and entities[1].native_value.timestamp() == at - 600
    )
    assert (await ws("profiles"))[-1]["weight"] == "sensor.dynamic"
    profiles.pop()
    history.notify()
    assert not weight.available and len(await ws("profiles")) == 1
    entry.async_on_unload.call_args.args[0]()
    await ws("records", **dict(args, revision=history.revision, target=""))
    print("PASS M9 discovery, guest, undo, stale edit, backup and dynamic sensors")


async def replay_history(hass, history, api, profile):
    """Run the C++ power-loss fixture through the real HA store and adapter."""

    def run_client():
        return subprocess.check_output(
            [sys.argv[1], "--history"], text=True, timeout=15
        ).splitlines()

    first, stats, *pages = await hass.async_add_executor_job(run_client)
    assert pages[0] == first
    assert json.loads(first)[0][7] is None
    assert json.loads(pages[1])[0][1:8] == [1700000000, 72.5, None, None, None, None, 75]
    before = len(history.data[profile]["rows"])
    pages.insert(0, first)

    def replay(service, args, **kwargs):
        payload = pages[0] if pages else "[]"
        if args["operation"] == "diagnostics":
            payload = stats
        elif args["operation"] == "history_ack":
            assert args["payload_hex"] == pages.pop(0)
            payload = "ok"
        return SimpleNamespace(
            success=True, response_data=json.dumps({"result": payload})
        )

    api.execute_service.side_effect = replay
    diag = await history.diagnostics()
    assert diag["transfer"]["restored"] == diag["transfer"]["queued"] == 256
    assert json.loads(pages[-1])[0][2] is None
    for _ in range(7):
        assert await history.pull()
    assert not pages
    stored = (await history.store.async_load())[profile]["rows"]
    assert len(stored) == before + 256
    for ts in range(1700000000, 1700000256):
        record = stored[str(ts)]
        assert record[0] == 72.5 and record[5] == 75
    print("PASS M8/M30/M31 C++ to HA, 256 unique readings after reboot, replay and post-ACK pulse")


if __name__ == "__main__":
    asyncio.run(run())
