"""Exercise two release ZIPs against isolated HA Core stores, without a network or device.

Run with Python 3.14 and HA Core installed. Both archives must be trusted.
Each stage starts a separate interpreter so no previous component code survives.
"""

import asyncio
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from zipfile import ZipFile

DOMAIN = "withings_local_manager"
OLD_SHA = "445e65ae8804b5214ddf3e6e81be120f2137768f4328fb0e3d349aafb1af4956"
BASE_TIME = 1750000000
PERSON = "1" * 32


def run(old, new):
    assert hashlib.sha256(old.read_bytes()).hexdigest() == OLD_SHA
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        for tag, package in (("old", old), ("new", new)):
            folder = root / tag / "custom_components" / DOMAIN
            with ZipFile(package) as archive:
                archive.extractall(folder)
        for mode in ("full", "reader"):
            for stage in ("seed", "upgrade", "resume", "restore", "verify"):
                subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(Path(__file__).resolve()),
                        "--stage",
                        stage,
                        mode,
                    ],
                    cwd=root,
                    check=True,
                    timeout=60,
                )


async def exercise(stage, mode):
    from homeassistant.components.frontend import DATA_PANELS
    from homeassistant.core import HomeAssistant

    old = stage == "seed"
    source = Path.cwd() / ("old" if old else "new")
    sys.path.insert(0, str(source))
    from custom_components import withings_local_manager as integration
    from custom_components.withings_local_manager import sensor

    folder = source / "custom_components" / DOMAIN
    assert Path(integration.__file__).parent == folder
    version = json.loads((folder / "manifest.json").read_text("utf8"))["version"]
    assert version == ("0.15.0" if old else "0.16.0")
    reader = mode == "reader"
    root = Path(
        mode, "fresh" if stage in ("restore", "verify") else "upgraded"
    ).resolve()
    root.mkdir(parents=True, exist_ok=True)
    hass = HomeAssistant(str(root))
    hass.http = SimpleNamespace(async_register_static_paths=AsyncMock())
    hass.config_entries = Mock()
    assert await integration.async_setup(hass, {})
    client = SimpleNamespace(
        user=SimpleNamespace(is_admin=True), send_error=Mock(), send_result=Mock()
    )

    async def ws(route, action, **args):
        name = f"{DOMAIN}/{route}"
        handler, schema = hass.data["websocket_api"][name]
        client.send_result.reset_mock()
        client.send_error.reset_mock()
        handler(hass, client, schema(dict(type=name, id=1, action=action, **args)))
        await hass.async_block_till_done(wait_background_tasks=True)
        client.send_error.assert_not_called()
        return client.send_result.call_args.args[1]

    queue = []
    ack_lost = False
    attempts = []
    proxy_version = "0.15.0" if stage in ("seed", "upgrade") else version

    address = "02:00:00:00:00:01"
    roster = "learn" if reader else "123"
    writes = "none" if reader else "profiles"
    stats = {
        k: 0
        for k in (
            "ok",
            "failed",
            "groups",
            "expected",
            "ms",
            "seen",
            "success",
            "failure",
            "retries",
            "queued",
            "restored",
        )
    }
    stats.update(
        capacity=256,
        rssi=-70,
        phase="idle",
        error_phase="idle",
        error="none",
        storage="ram",
    )

    async def service(_service, args, **kwargs):
        op = args["operation"]
        if op == "history_ack":
            attempts.append(args["payload_hex"])
            assert queue and args["payload_hex"] == json.dumps(queue[0])
            on_disk = json.loads(
                (root / ".storage" / f"{DOMAIN}.history").read_text("utf8")
            )
            assert all(
                str(row[1]) in on_disk["data"][PERSON]["rows"] for row in queue[0]
            )
            if ack_lost:
                raise TimeoutError("Simulated outage after saving")
            queue.pop(0)
            value = "ok"
        else:
            value = {
                "info": f"1|{proxy_version}|WBS13|1|{address}||{roster}",
                "status_v4": f"|idle|idle|1|{writes}",
                "diagnostics": json.dumps(stats),
                "history_members": "ok",
                "history": json.dumps(queue[0] if queue else []),
                "discover_users": "rejected",
            }[op]
        return SimpleNamespace(
            success=True, response_data=json.dumps({"result": value})
        )

    proxy = SimpleNamespace(
        available=True,
        device_info=SimpleNamespace(name="lab"),
        services={1: SimpleNamespace(name="wlm_control")},
        client=SimpleNamespace(execute_service=service),
    )
    hass.config_entries.async_loaded_entries.return_value = [
        SimpleNamespace(data={"noise_psk": "mock"}, runtime_data=proxy)
    ]
    assert await integration.async_setup_entry(hass, None)
    assert hass.data[DATA_PANELS][integration.PANEL].require_admin
    runtime = hass.data[DOMAIN]
    profile = {
        "id": PERSON,
        "initials": "EX",
        "name": "Example",
        "height_cm": 170,
        "sex": "female",
        "birth_date": "1988-04-15",
        "weight_kg": 72.5,
        "screens": ["weight", "heart_rate", "fat_mass"],
    }
    doc = {
        "format": "withings-local-roster/1",
        "archive": {},
        "base": {"profiles": [profile], "users": [{"id": 123, "sn": "EX", "ft": []}]},
    }
    if reader:
        doc.update(format="withings-local-mapping/1", address=address, identity="")
        doc["base"]["users"][0].pop("ft")
    saved = Path(mode, "backup.json")
    if not old:
        original = json.loads(saved.read_text("utf8"))
    if old or stage == "restore":
        assert not runtime["bridge"] and not runtime["state"]["profiles"]
        await ws(
            "setup",
            "connect",
            revision=runtime["state"]["revision"],
            node="lab",
            **({"local_only": True, "address": address} if reader else {}),
            document=doc if old else original["connection"],
            access="b" * 64,
            confirmed=True,
        )
        assert await integration.async_unload_entry(hass, None)
        assert await integration.async_setup_entry(hass, None)
        runtime = hass.data[DOMAIN]
    history = runtime["history"]
    await history.sync_members()
    assert history.routes
    assert runtime["state"]["profiles"] == [profile]
    sensors = []
    await sensor.async_setup_entry(hass, Mock(), sensors.extend)
    ids = sorted(s.unique_id for s in sensors)
    assert len(set(ids)) == len(ids) == 10
    connection = await ws("setup", "export")
    assert "access" not in connection

    def row(offset, weight, bpm=None):
        return [123, BASE_TIME + offset, weight, None, None, None, None, bpm] + [
            None
        ] * 5

    if old:
        queue.append([row(0, 72.5, 76), row(1, 73)])
        assert await history.pull() and not queue
        await history.mark(PERSON, BASE_TIME + 1, True)
        await ws("manage", "backup", revision=runtime["state"]["revision"])
        assert runtime["state"]["backups"]
        saved.write_text(
            json.dumps(
                {
                    "connection": connection,
                    "ids": ids,
                    "state": runtime["state"],
                    "ledger": await ws("records", "export"),
                }
            ),
            encoding="utf8",
        )
        print(
            mode,
            "PASS published v0.15.0, persistent profile, backup, two readings and exclusion",
        )
    else:
        assert ids == original["ids"] and connection == original["connection"]
        if stage in ("upgrade", "resume"):
            assert runtime["state"] == original["state"]
        if stage == "upgrade":
            assert await ws("records", "export") == original["ledger"]
            queue.append([row(2, 72.75)])
            # A failed disk write must never release the ESP32 queue.
            with patch.object(history.store, "async_save", side_effect=OSError):
                await history.refresh()
            assert not attempts and not history.online and history.problem == "storage"
            assert history.data == original["ledger"]["data"]
            history.checked = -1e9
            ack_lost = True
            await history.refresh()
            assert attempts == [json.dumps(queue[0])] and history.problem == "ack"
            assert (
                not history.online
                and queue
                and str(BASE_TIME + 2) in history.data[PERSON]["rows"]
            )
            Path(mode, "unacked.json").write_text(json.dumps(queue))
            print(
                "PASS upgrade, old proxy, preserved sensors, disk failure + lost ACK"
            )
        elif stage == "resume":
            assert str(BASE_TIME + 2) in history.data[PERSON]["rows"]
            queue.extend(json.loads(Path(mode, "unacked.json").read_text()))
            queue.append([row(2, None, 78), row(3, 73, 82), row(4, 73, 84)])
            while queue:
                previous = len(queue)
                assert await history.pull() and len(queue) < previous
            data = history.data[PERSON]
            assert len(data["rows"]) == 5 and data["rows"][str(BASE_TIME + 2)][5] == 78
            assert data["excluded"] == [BASE_TIME + 1]
            print(
                "PASS restart, redelivery, late pulse, equal weights at distinct times"
            )
        else:
            if stage == "restore":
                assert not history.data
                for expected in (2, 0):
                    result = await ws(
                        "records",
                        "restore",
                        document=original["ledger"],
                        revision=history.revision,
                        confirmed=True,
                    )
                    assert result["added"] == expected
            assert await ws("records", "export") == original["ledger"]
            print(
                "PASS", stage, "connection, original sensor IDs, history and exclusions"
            )
    assert await integration.async_unload_entry(hass, None)


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        raise SystemExit("usage: upgrade_smoke.py <v0.15.0.zip> <v0.16.0.zip>")
    if sys.argv[1] == "--stage":
        asyncio.run(exercise(sys.argv[2], sys.argv[3]))
    else:
        run(Path(sys.argv[1]), Path(sys.argv[2]))
