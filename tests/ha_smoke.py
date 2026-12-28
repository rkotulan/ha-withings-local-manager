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
    sensor,
)
from custom_components.withings_local_manager.config_flow import ManagerFlow
from custom_components.withings_local_manager.history import merge
from custom_components.withings_local_manager.onboarding import ROSTER, candidates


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
        print("PASS M7 multi-page backlog, member isolation and late details")
        print("PASS M7 history persistence, replay, permissions, exclusion and restore")
        await check_library(hass, client, history, original, at)
        await check_setup(client, base, sample)
        await check_first_run(client, original, sample)
        await check_save(client, original)
        if len(sys.argv) >= 2:
            await replay_history(hass, history, api, original["id"])
        assert await async_unload_entry(hass, None)
        print(
            "PASS HA Core panel registration, permissions, stale revision, persistence and reload"
        )


async def check_save(client, original):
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
    before = json.dumps(runtime["bridge"].data)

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
    assert len(key_writes) == 2 and json.dumps(runtime["bridge"].data) == before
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
    assert "key_offer" not in runtime
    print(
        "PASS M23 admin, sealed transfer, invalid data, replay and no persistent HA key"
    )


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
        device_info = "1|0.12.0|WBS13|1|02:00:00:00:00:01||123"
        response_info = device_info
        queued = 0

        async def service(_service, args, **_kwargs):
            op = args["operation"]
            operations.append(op)
            result = {
                "info": response_info,
                "scale_status": status_report,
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
        assert "inspect_only: true" in inspection and "type: local" in inspection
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
        alternate = await setup(
            "yaml", address=mac, identity=identity, pairing=True, document=doc
        )
        assert identity in alternate and "allow_pairing: true" in alternate
        config = await setup("yaml", address=mac, document=doc)
        managed = await setup("yaml", address=mac, document=doc, managed_key=True)
        assert "allow_key_update: true" in managed and "association_key" not in managed
        assert "ref: v0.15.0" in config and "path: esphome/components" in config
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
        assert await async_unload_entry(hass, None)
        print(
            "PASS M10 admin setup, BLE candidates, YAML, proxy access, reload, secret-free backup and relink guard"
        )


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
    for _ in range(6):
        assert await history.pull()
    assert not pages
    stored = (await history.store.async_load())[profile]["rows"]
    assert len(stored) == before + 256
    for ts in range(1700000000, 1700000256):
        record = stored[str(ts)]
        assert record[0] == 72.5 and record[5] == 75
    print("PASS M8 C++ to HA Core, 256 unique readings after reboot and partial replay")


if __name__ == "__main__":
    asyncio.run(run())
