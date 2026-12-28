"""Run the real web component against the Python model, with synthetic data."""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

component = (
    Path(__file__).resolve().parents[1] / "custom_components" / "withings_local_manager"
)
sys.path.insert(0, str(component))
from model import Invalid, initial, transition

state = initial()
operations = []
sync = {}
queued = []
permissions = {"writes": "none", "can_pair": False, "screens_only": True}
linked = True
current_node = "lab"
learning = False
matched = []
report = {
    "state": "online",
    "problem": "none",
    "last_ack": 1750001000,
    "last_saved": 1750001000,
    "last_added": 2,
    "transfer": {
        "phase": "complete",
        "ok": 5,
        "failed": 1,
        "retries": 2,
        "rssi": -70,
        "seen": 1750000000,
        "success": 1750000005,
        "failure": 1749999900,
        "error": "timeout",
        "error_phase": "read",
        "groups": 31,
        "expected": 31,
        "queued": 6,
        "capacity": 256,
        "restored": 4,
        "storage": "flash",
        "ms": 5000,
    },
}


def manage(msg):
    global state, linked, current_node, learning
    assert "Z" * 32 not in json.dumps(msg)
    if msg["type"] == "withings_local_manager/setup":
        if msg["action"] == "discover":
            return [
                {
                    "address": "02:00:00:00:00:03",
                    "identity": "02:00:00:00:00:33",
                    "rssi": -42,
                    "age": 140,
                },
                {
                    "address": "02:00:00:00:00:02",
                    "identity": None,
                    "rssi": -60,
                    "age": 1,
                },
                {
                    "address": "02:00:00:00:00:01",
                    "identity": "02:00:00:00:00:99",
                    "rssi": -70,
                    "age": 2,
                },
            ]
        if msg["action"] == "verify_start":
            return {"state": "waiting", "token": "watch"}
        if msg["action"] == "verify_read":
            assert msg["token"] == "watch"
            return {
                "state": "received",
                "readings": [{"name": "Example <A>", "at": 1750000000}],
            }
        if msg["action"] == "learn_yaml":
            assert (
                msg["address"] == "02:00:00:00:00:01"
                and msg["identity"] == "02:00:00:00:00:99"
            )
            assert msg["node"] == "body-smart-start" and msg["source"] == "github"
            assert "access" not in msg and "document" not in msg
            assert msg["managed_key"]
            return "body_smart:\n  learn_members: true\n"
        if msg["action"] == "connect" and msg.get("local_only"):
            assert msg["confirmed"] and "document" not in msg and msg["node"] == "lab"
            linked = learning = True
            return True
        if msg["action"] == "learn_start":
            assert msg["target"] == state["profiles"][0]["id"]
            return {"state": "waiting", "token": "preview"}
        if msg["action"] == "learn_read":
            assert msg["token"] == "preview"
            return {"state": "review", "at": 1750000000, "kg": 61.25}
        if msg["action"] == "learn_confirm":
            assert msg["token"] == "preview" and msg["confirmed"]
            matched.append(msg["target"])
            return {"state": "saved", "at": 1750000000}
        if msg["action"].startswith("inspect_"):
            assert msg["node"] == "body-smart-check" and "document" not in msg
            assert msg["address"] == "02:00:00:00:00:02"
            if msg["action"] == "inspect_yaml":
                assert "access" not in msg
                return "body_smart:\n  inspect_only: true\n"
            assert msg["access"] == "b" * 64
            if msg["action"] == "inspect_start":
                assert msg["confirmed"]
                return "pairing"
            if msg["action"] == "inspect_status":
                return "pin"
            assert msg["action"] == "inspect_pin" and msg["pin"] == "001234"
            return "factory"
        if msg["action"] == "yaml":
            assert (
                msg["writes"] == "screens" and msg["flash"] and msg["source"] == "local"
            )
            return "esphome:\n  name: body-smart-lab\n"
        if msg["action"] == "preview_proxy":
            assert msg["node"] == "new-node" and msg["address"] == "02:00:00:00:00:01"
            return {
                "token": "preview",
                "node": "new-node",
                "pair": True,
                "writes": "screens",
                "profiles": 1,
                "firmware": "0.12.0",
                "address": msg["address"],
            }
        if msg["action"] == "replace_proxy":
            assert (
                msg["token"] == "preview" and msg["confirmed"] and msg["disconnected"]
            )
            current_node = "new-node"
            return True
        if msg["action"] == "connect":
            assert (
                msg["confirmed"]
                and msg["node"] == "lab"
                and "access" not in msg["document"]
            )
            linked = True
            return True
        return {
            "linked": current_node if linked else None,
            "local_only": learning,
            "mapped": matched,
            "nodes": ["lab", "new-node"],
            "address": "02:00:00:00:00:01",
            "compatibility": "compatible",
            "firmware": "0.12.0",
            "scale": {
                "firmware": 1311,
                "installation": "installed",
                "bond": "saved",
                "pair": "idle",
            }
            if linked
            else None,
            "nearby": [{"address": "02:00:00:00:00:01", "rssi": -56}],
        }
    if msg["type"] == "withings_local_manager/records":
        target = msg.get("target", "")
        return {
            "active": {"abc": "Test"},
            "names": {"abc": "Test"},
            "source": "guest",
            "revision": "a",
            "offset": 0,
            "total": 1,
            "rows": [{"at": 1750000000, "kg": 62.01, "to": target}],
            "guests": int(not target),
        }
    if msg["type"] == "withings_local_manager/device":
        op = msg["action"]
        if op == "diagnostics":
            return report
        operations.append(op)
        view = {
            **permissions,
            "node": "test-proxy",
            "pair": "idle",
            "status": "seed",
            "ticket": "",
            "changes": {"edited": ["ABC"], "added": [], "removed": [], "screens": 1},
            "changed": True,
        }
        if op == "preview":
            view.update(token="test", mode=permissions["writes"], names=["Example <A>"])
            if permissions["writes"] == "profiles":
                view.update(old_values=[{"height_cm": 170}], profile_queue=True)
                view["changes"]["removed"] = ["ZZ"]
        if permissions.get("replace"):
            view.update(ticket="test", status="retry")
        if op == "send":
            assert msg["confirmed"] and msg["target"] == "test"
            if permissions["writes"] == "profiles":
                assert msg["confirm_removal"]
            view.update(ticket="test", status="queued")
        if op == "cancel":
            assert msg["target"] == "test"
            view.update(status="cancelled")
        if op == "pair":
            view.update(pair="pin")
        if op == "stop_pair":
            view.update(pair="pair_cancelled")
        if op == "pin":
            assert msg["pin"] == "012345"
            view.update(pair="paired")
        return view
    assert msg["type"] == "withings_local_manager/manage"
    try:
        snapshot = None
        if (
            linked
            and msg.get("include_scale_backup")
            and "profile_backup" in permissions
        ):
            snapshot = {
                "id": "scale-legacy",
                "kind": "scale",
                "created": None,
                "profiles": permissions["profile_backup"],
            }
        if msg["action"] != "get":
            state = transition(state, msg, scale_backup=snapshot)
        if msg.get("sync"):
            queued.append(msg["action"])
            sync.update(status="profiles_queued", pending=True)
        backups = [snapshot, *state["backups"]] if snapshot else state["backups"]
        return {**state, "linked": linked, "sync": sync, "backups": backups}
    except Invalid as exc:
        return {"error": str(exc)}


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.environ.get("TEST_BROWSER"))
    page = browser.new_page(viewport={"width": 360, "height": 780})
    page.set_default_timeout(4000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda dialog: dialog.accept())
    page.expose_function("manage", manage)
    page.set_content("<withings-local-manager></withings-local-manager>")
    page.add_script_tag(path=str(component / "panel.js"))

    def language(code):
        page.evaluate(
            """language => {document.querySelector("withings-local-manager").hass={language,
          async callWS(msg){const r=await manage(msg); if(r.error)throw {code:r.error}; return r;}}}""",
            code,
        )

    language("en-GB")
    page.get_by_text("Create your first profile", exact=True).wait_for()

    def click(cmd):
        page.locator(f'[data-cmd="{cmd}"]').first.click()

    def field(name, value):
        page.locator(f'input[name="{name}"]').fill(value)

    def fits():
        assert page.evaluate(
            """() => {let e=document.querySelector('withings-local-manager');return e.scrollWidth<=e.clientWidth+1;}"""
        )

    click("add")
    page.get_by_text("New profile", exact=True).wait_for()
    fits()
    field("name", "Test <A>")
    field("initials", "abc")
    field("height_cm", "172")
    field("weight_kg", "72.53")
    click("full")
    page.get_by_role("button", name="Move down · Fat mass").wait_for()
    click("down")
    page.locator("input[value=heart_rate]").uncheck()
    language("cs-CZ")
    page.get_by_text("Nový profil", exact=True).wait_for()
    assert page.locator("input[name=name]").input_value() == "Test <A>"
    assert not page.locator("input[value=heart_rate]").is_checked()
    page.locator("[type=submit]").click()
    page.get_by_text("Test <A>", exact=False).first.wait_for()
    page.get_by_text("Orientační hmotnost 72,53 kg", exact=False).wait_for()
    language("en")
    page.get_by_text("Reference weight 72.53 kg", exact=False).wait_for()
    fits()
    assert state["profiles"][0]["screens"] == [
        "weight",
        "muscle_mass",
        "fat_mass",
        "visceral_fat",
    ]
    # Simulate a device import with gram precision. A screen-only edit must
    # preserve the raw value even though the form shows only two decimals.
    state["profiles"][0]["weight_kg"] = 72.525
    page.evaluate("document.querySelector('withings-local-manager').load('get')")
    page.locator("[data-cmd=edit]").wait_for()
    click("edit")
    page.get_by_text("Edit profile", exact=True).wait_for()
    assert page.locator("input[name=weight_kg]").input_value() == "72.53"
    click("minimal")
    page.locator("[type=submit]").click()
    page.locator("[data-cmd=edit]").wait_for()
    assert state["profiles"][0]["screens"] == ["weight"]
    assert state["profiles"][0]["weight_kg"] == 72.525
    assert state["profiles"][0]["height_cm"] == 172
    click("backups")
    page.get_by_text("Profile and screen backups", exact=True).wait_for()
    fits()
    click("restore")
    page.get_by_text("Visceral fat").wait_for()
    page.set_viewport_size({"width": 1080, "height": 900})
    click("backups")
    click("backup")
    page.get_by_text("Manual ·", exact=False).first.wait_for()
    with page.expect_download() as downloaded:
        click("export")
    click("profiles")
    click("edit")
    click("delete")
    page.locator("[data-cmd=add]").wait_for()
    assert state["profiles"] == []
    click("backups")
    page.locator("#upload").set_input_files(downloaded.value.path())
    page.get_by_text("Profiles · 1").wait_for()
    language("cs")
    page.get_by_text("Profily · 1").wait_for()
    click("backups")
    page.get_by_text("Ruční ·", exact=False).first.wait_for()
    page.locator("#upload").set_input_files(
        {"name": "bad.json", "mimeType": "application/json", "buffer": b"{}"}
    )
    page.get_by_text("Zkontroluj údaje a formát zálohy.", exact=False).wait_for()
    language("en-US")
    page.get_by_text("Check the profile or backup format.", exact=False).wait_for()
    assert len(state["profiles"]) == 1
    page.set_viewport_size({"width": 360, "height": 800})
    click("device")
    page.get_by_text("Scale transfers", exact=True).wait_for()
    page.get_by_text("-70 dBm", exact=True).wait_for()
    page.get_by_text("6 / 256", exact=True).wait_for()
    assert not page.locator("nav [data-cmd=setup]").count()
    assert page.locator("nav [data-cmd=device].selected").count() == 1
    assert not page.locator("#diagnostics").evaluate("el => el.open")
    report["transfer"]["phase"] = "failed"
    page.evaluate('document.querySelector("withings-local-manager").readDiagnostics()')
    page.locator("#transfer-health .warn").filter(has_text="Timed out").wait_for()
    report["transfer"]["phase"] = "complete"
    page.evaluate('document.querySelector("withings-local-manager").readDiagnostics()')
    page.locator("#transfer-health .warn").wait_for(state="hidden")
    page.locator("#diagnostics summary").click()
    page.get_by_text("Reading measurements · Timed out", exact=False).wait_for()
    fits()
    page.get_by_text("Read only", exact=True).wait_for()
    assert not page.locator("[data-cmd=dev-pair],[data-cmd=dev-preview]").count()
    permissions.update(writes="screens", can_pair=True)
    click("dev-status")
    click("dev-preview")
    page.get_by_text("ABC · Example <A>", exact=True).wait_for()
    page.get_by_text("1. Weight", exact=True).wait_for()
    click("dev-send")
    page.get_by_text("Review the full list", exact=False).wait_for()
    assert operations == ["status", "status", "preview"]
    fits()
    page.locator("#reviewed").check()
    report["problem"] = "ack"
    page.evaluate('document.querySelector("withings-local-manager").readDiagnostics()')
    page.get_by_text("Proxy acknowledgement missing", exact=False).wait_for()
    assert page.locator("#reviewed").is_checked()
    assert page.locator("#diagnostics").evaluate("el => el.open")
    page.locator("#diagnostics summary").click()
    assert page.get_by_text("Proxy acknowledgement missing", exact=False).is_visible()
    click("dev-send")
    click("dev-cancel")
    page.get_by_text("Cancelled before writing.", exact=True).wait_for()
    assert not page.locator("[data-cmd=dev-pair]").is_visible()
    page.locator("#pairing summary").click()
    click("dev-pair")
    click("dev-stop_pair")
    page.get_by_text("Pairing cancelled.", exact=True).wait_for()
    click("dev-pair")
    page.locator("#pin").fill("012345")
    report["transfer"]["storage"] = "error"
    page.evaluate('document.querySelector("withings-local-manager").readDiagnostics()')
    page.get_by_text("Flash backup unavailable", exact=False).wait_for()
    assert page.locator("#pin").input_value() == "012345"
    click("dev-pin")
    page.get_by_text("The scale confirmed pairing.", exact=True).wait_for()
    assert operations[-6:] == ["send", "cancel", "pair", "stop_pair", "pair", "pin"]
    permissions.update(writes="profiles", screens_only=False)
    click("dev-status")
    page.get_by_text("Profiles and screens", exact=True).wait_for()
    click("dev-preview")
    page.get_by_text("172 cm · 72.53 kg", exact=False).wait_for()
    page.get_by_text("Height · 170 cm →", exact=False).wait_for()
    page.locator("#reviewed").check()
    click("dev-send")
    page.get_by_text("Confirm removal", exact=False).wait_for()
    page.locator("#remove-confirmed").check()
    fits()
    click("dev-send")
    page.get_by_text("Cancel transfer", exact=True).wait_for()
    permissions.update(
        recovery=True, review_profiles=[dict(state["profiles"][0], height_cm=179)]
    )
    click("dev-status")
    click("dev-preview")
    page.get_by_text("179 cm · 72.53 kg", exact=False).wait_for()
    page.locator("#reviewed").check()
    page.locator("#remove-confirmed").check()
    click("dev-send")
    page.get_by_text("Confirm resending", exact=False).wait_for()
    language("cs")
    page.get_by_text("Zkontroloval jsem váhu", exact=False).wait_for()
    page.get_by_text("Přenosy z váhy", exact=True).wait_for()
    page.get_by_text("Chybí potvrzení proxy", exact=False).wait_for()
    fits()
    language("en-US")
    permissions.pop("review_profiles")
    permissions.pop("recovery")
    permissions.update(writes="screens", screens_only=True, durable=True, replace=True)
    click("dev-status")
    page.get_by_text("Stop retries", exact=True).wait_for()
    click("dev-preview")
    page.get_by_text("Only this list", exact=False).wait_for()
    page.locator("#reviewed").check()
    page.wait_for_timeout(2200)
    assert page.locator("#reviewed").is_checked()
    assert not page.locator("#diagnostics").evaluate("el => el.open")
    fits()
    permissions.update(
        writes="profiles",
        replace=False,
        profile_backup=[dict(state["profiles"][0], height_cm=171)],
    )
    click("dev-status")
    page.locator("[data-cmd=dev-preview]").wait_for()
    assert not page.locator("[data-cmd=restore-profiles]").count()
    assert not page.get_by_text("Pre-transfer profile backup").count()
    before_restore = list(operations)
    click("backups")
    page.get_by_text("Before the last write to the scale", exact=True).wait_for()
    card = page.locator("section").filter(has_text="Before the last write to the scale")
    assert not card.locator("[data-cmd=delete_backup]").count()
    assert page.locator("[data-cmd=restore]").count() == len(state["backups"]) + 1
    assert "1970" not in card.inner_text()
    with page.expect_download() as exported:
        card.locator("[data-cmd=export]").click()
    doc = json.loads(exported.value.path().read_bytes())
    assert doc == {
        "format": "withings-local-manager/1",
        "profiles": permissions["profile_backup"],
    }
    language("cs")
    page.get_by_text("Před posledním zápisem do váhy", exact=True).wait_for()
    fits()
    language("en")
    card.get_by_role("button", name="Restore", exact=True).click()
    page.get_by_text("171 cm", exact=False).wait_for()
    assert state["profiles"][0]["height_cm"] == 171
    assert operations == before_restore and not queued and state["review_required"]
    print(
        "PASS M22 unified backup list, Czech and English, protected download and draft-only restore"
    )
    click("records")
    page.locator("#to-1750000000").select_option("abc")
    click("rec-move")
    page.get_by_text("Undo", exact=True).wait_for()
    fits()
    click("rec-undo")
    page.locator("#to-1750000000").wait_for()
    linked = False
    page.evaluate(
        "document.body.replaceChildren(document.createElement('withings-local-manager'))"
    )
    language("en-US")
    click("setup")
    page.get_by_text("To prepare credentials open HA", exact=False).wait_for()
    assert not page.locator("#start-key").count()
    page.set_viewport_size({"width": 360, "height": 780})
    page.evaluate("""Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{
    const lines=text.trim().split('\\n');
    window.managedCopy = lines.length===2 && !text.includes("association_key");
    window.localCopy = lines.length===3 && lines[0].startsWith('body_smart_start_wlm_access:') &&
        JSON.parse(lines[0].split(': ')[1]).length===64 &&
        atob(JSON.parse(lines[1].split(': ')[1])).length===32 &&
        JSON.parse(lines[2].split(': ')[1])==='Z'.repeat(32);
    }}})""")
    click("setup")
    click("discover")
    page.get_by_text("Old advertisement.", exact=False).wait_for()
    assert page.locator('[data-cmd="use-scale"]').count() == 1
    click("use-scale")
    assert page.locator("#start-address").input_value() == "02:00:00:00:00:01"
    assert page.locator("#start-identity").input_value() == "02:00:00:00:00:99"
    page.locator("#start-address").fill("02:00:00:00:00:04")
    assert page.locator("#start-identity").input_value() == ""
    click("use-scale")
    fits()
    page.get_by_text("Prepare keys for secrets.yaml", exact=True).click()
    assert page.locator("#start-source").input_value() == "github"
    assert page.locator("#start-managed").is_checked()
    assert not page.locator("#start-key").is_visible()
    page.locator("#start-managed").uncheck()
    page.locator("#start-key").fill("Z" * 32)
    click("secret-copy")
    page.get_by_text("Copied. Save", exact=False).wait_for()
    assert (
        page.evaluate("window.localCopy")
        and not page.locator("#start-key").input_value()
    )
    page.locator("#start-managed").check()
    assert not page.locator("#start-key").is_visible()
    click("secret-copy")
    page.wait_for_function("window.managedCopy === true")
    with page.expect_download() as download:
        click("setup-learn_yaml")
    assert download.value.suggested_filename == "body-smart-start.yaml"
    page.locator("#start-proxy").select_option("lab")
    page.locator("#start-access").fill("a" * 64)
    page.locator("#start-confirm").check()
    click("setup-start")
    click("learn-start")
    click("learn-read")
    page.get_by_text("61.25 kg", exact=False).wait_for()
    click("learn-confirm")
    assert not matched
    language("cs")
    page.locator("#learn-confirm").check()
    click("learn-confirm")
    page.get_by_text("První vážení bylo uloženo.", exact=False).wait_for()
    fits()
    with page.expect_download() as download:
        page.locator("#card-config summary").click()
        click("card-yaml")
    assert "managed: withings" in download.value.path().read_text()
    learning = linked = False
    page.evaluate(
        "document.body.replaceChildren(document.createElement('withings-local-manager'))"
    )
    language("en-US")
    click("setup")
    page.locator("#lab summary").click()
    page.locator("#lab-address").fill("02:00:00:00:00:02")
    with page.expect_download() as download:
        click("lab-yaml")
    assert download.value.suggested_filename == "body-smart-check.yaml"
    page.locator("#lab-access").fill("b" * 64)
    click("lab-start")
    assert page.locator("#lab-confirm").evaluate("e => e.matches(':focus')")
    page.locator("#lab-confirm").check()
    click("lab-start")
    page.locator("#lab-pin").fill("001234")
    click("lab-pin")
    page.get_by_text("Scale reports factory state", exact=False).wait_for()
    assert (
        page.locator("#lab-access").input_value()
        == page.locator("#lab-pin").input_value()
        == ""
    )
    fits()
    page.locator("#lab summary").click()
    example = {
        "node": "lab",
        "access": "a" * 64,
        "base": {"profiles": [{"initials": "ABC"}], "users": [{"id": 123}]},
    }
    page.locator("#roster-file").set_input_files(
        {
            "name": "example.json",
            "mimeType": "application/json",
            "buffer": json.dumps(example).encode(),
        }
    )
    click("discover")
    click("use-scale")
    assert page.locator("#ble-address").input_value() == "02:00:00:00:00:01"
    assert page.locator("#scale-identity").input_value() == "02:00:00:00:00:99"
    page.locator("#setup-node").select_option("lab")
    page.get_by_text("Prepare YAML for a new ESP32", exact=True).click()
    assert page.locator("#component-source").input_value() == "github"
    assert page.locator("#node-managed").is_checked()
    assert page.locator("#writes").input_value() == "none"
    assert not page.locator("#enable-pair").is_checked()
    page.locator("#writes").select_option("screens")
    page.locator("#component-source").select_option("local")
    page.locator("#flash").check()
    fits()
    with page.expect_download() as download:
        click("setup-yaml")
    assert download.value.suggested_filename.endswith(".yaml")
    page.locator("#setup-access").fill("a" * 64)
    page.locator("#setup-confirm").check()
    fits()
    click("setup-connect")
    page.get_by_text("Linked · lab", exact=True).wait_for()
    assert not page.locator("#scale-info").evaluate("el => el.open")
    page.locator("#scale-info summary").click()
    page.get_by_text("Installed · 00", exact=True).wait_for()
    assert not page.locator('[data-cmd="use-scale"]').count()
    click("verify-start")
    page.get_by_text("Weigh once now.", exact=False).wait_for()
    click("verify-stop")
    page.get_by_text("Start before weighing.", exact=False).wait_for()
    language("cs")
    page.locator("#backup-settings summary").click()
    page.get_by_text("Stáhnout zálohu připojení", exact=True).wait_for()
    page.get_by_text("Kompatibilní firmware", exact=False).wait_for()
    page.get_by_text("Uloženo v ESP32", exact=True).wait_for()
    click("verify-start")
    page.get_by_text("Nové měření uloženo v HA", exact=True).wait_for(timeout=7500)
    assert "Example <A>" in page.locator("#reading-check").inner_text()
    fits()
    print(
        "PASS M15 device selection, address autofill, stale and incomplete records, fresh verification"
    )
    page.get_by_text("Zjistit stav instalace bez klíče", exact=True).click()
    page.locator("#lab-address").fill("02:00:00:00:00:02")
    page.locator("#lab-access").fill("b" * 64)
    click("lab-status")
    page.get_by_text("Zadej šestimístný PIN z displeje váhy.", exact=True).wait_for()
    page.locator("#lab-pin").fill("001234")
    click("lab-pin")
    page.get_by_text("Váha hlásí tovární stav", exact=False).wait_for()
    fits()
    page.locator("#lab summary").click()
    page.locator("#replace-settings > summary").click()
    page.locator("#replacement").select_option("new-node")
    page.locator("#replacement-key").fill("b" * 64)
    click("setup-preview_proxy")
    page.locator("#disconnected").wait_for()
    click("setup-replace_proxy")
    assert current_node == "lab"
    fits()
    page.locator("#disconnected").check()
    click("setup-replace_proxy")
    page.get_by_text("Propojeno · new-node", exact=True).wait_for()
    click("back-scale")
    page.get_by_text("Přenosy z váhy", exact=True).wait_for()
    click("setup")
    page.get_by_text("Propojeno · new-node", exact=True).wait_for()
    assert page.locator("nav [data-cmd=device].selected").count() == 1
    fits()
    sync.update(status="ack", eligible=["add"], writes="profiles")
    click("profiles")
    page.get_by_text("Synchronizováno", exact=True).wait_for()
    click("add")
    field("name", "Trial")
    field("initials", "T21")
    field("height_cm", "180")
    field("weight_kg", "90")
    field("birth_date", "1990-01-01")
    page.locator("select[name=sex]").select_option("male")
    page.get_by_role("button", name="Uložit", exact=True).click()
    page.get_by_text("Čeká na další vážení", exact=True).wait_for()
    assert queued == ["add"]
    fits()
    language("en")
    page.get_by_text("Waiting for next weigh-in", exact=True).wait_for()
    sync.update(status="ack", pending=False)
    page.get_by_text("Synced", exact=True).wait_for(timeout=7000)
    assert queued == ["add"]
    print("PASS M21 single save, live status in Czech and English, no duplicate send")
    # A local fixture for secure-context Web Crypto. No external requests.
    permissions.update(writes="profiles", key_source="missing", replace=False)
    click("device")
    page.get_by_text("Open Home Assistant over HTTPS", exact=False).wait_for()
    assert not page.locator("#association").count()
    page.route(
        "https://panel.test/**",
        lambda route: route.fulfill(
            content_type="text/html",
            body="<withings-local-manager></withings-local-manager>",
        ),
    )
    page.goto("https://panel.test/")
    page.add_script_tag(path=str(component / "panel.js"))
    page.evaluate("""async () => {
        const original = window.manage;
        const algorithm = {name:"RSA-OAEP",modulusLength:2048,publicExponent:new Uint8Array([1,0,1]),hash:"SHA-256"};
        const keys = await crypto.subtle.generateKey(algorithm,true,["encrypt","decrypt"]);
        const pub = new Uint8Array(await crypto.subtle.exportKey("spki",keys.publicKey));
        window.secretOps = [];
        window.manage = async msg => {
          if (JSON.stringify(msg).includes("Z".repeat(32))) throw Error("unsealed field");
          if (msg.type !== "withings_local_manager/association") return original(msg);
          window.secretOps.push(msg.action);
          if (msg.action === "prepare") return {token:"once",public:btoa(String.fromCharCode(...pub))};
          const bytes = Uint8Array.from(atob(msg.envelope),c=>c.charCodeAt(0));
          const plain = await crypto.subtle.decrypt(algorithm,keys.privateKey,bytes);
          if (!msg.confirmed || msg.token !== "once" || new TextDecoder().decode(plain) !== "Z".repeat(32)) throw Error("invalid key");
          return {source:"stored"};
        };
    }""")
    language("cs")
    click("device")
    page.get_by_text("Klíč zatím chybí", exact=True).wait_for()
    assert not page.locator("[data-cmd=dev-pair]").count()
    page.locator("#association").fill("short")
    click("save-association")
    page.get_by_text("Zadej přesně 32", exact=False).wait_for()
    assert not page.evaluate("window.secretOps")
    dialog = page.get_by_role("dialog")
    for cancel in ("escape", "button", "render"):
        page.locator("#association").fill("Z" * 32)
        click("save-association")
        dialog.get_by_text("Uložit asociační klíč?", exact=True).wait_for()
        assert (
            "test-proxy" in dialog.inner_text() and "Z" * 32 not in dialog.inner_html()
        )
        assert page.locator("#association").input_value() == ""
        assert dialog.get_by_role("button", name="Zrušit").evaluate(
            "e => e.matches(':focus')"
        )
        assert dialog.evaluate(
            "e => e.scrollWidth <= e.clientWidth && e.matches(':modal')"
        )
        if cancel == "escape":
            page.keyboard.press("Escape")
        elif cancel == "render":
            language("en")
        else:
            dialog.get_by_role("button", name="Zrušit").click()
        dialog.wait_for(state="detached")
        assert not page.evaluate("window.secretOps")
    language("cs")
    page.locator("#association").fill("Z" * 32)
    click("save-association")
    dialog.get_by_role("button", name="Uložit do ESP32").click()
    page.get_by_text("Klíč uložený v ESP32", exact=True).wait_for()
    assert page.evaluate("window.secretOps") == ["prepare", "save"]
    assert page.locator("#association").input_value() == ""
    language("en")
    page.get_by_text("Key stored on ESP32", exact=True).wait_for()
    page.locator("#association").fill("Z" * 32)
    page.locator("#scale-key summary").click()
    page.wait_for_function("""() => document.querySelector("withings-local-manager")
      .shadowRoot.querySelector("#association").value === "" """)
    page.locator("#scale-key summary").click()
    page.set_viewport_size({"width": 1080, "height": 800})
    page.locator("#association").fill("Z" * 32)
    click("save-association")
    dialog.get_by_text("Save association key?", exact=True).wait_for()
    dialog.get_by_role("button", name="Cancel").click()
    dialog.wait_for(state="detached")
    assert page.evaluate("window.secretOps") == ["prepare", "save"]
    fits()
    print("PASS M23 browser HTTPS, validation, sealed credential and cleared input")
    assert not page.locator("#trust-http").count()
    # Use a separate HTTPS test origin to verify the real HTTP fallback against
    # native WebCrypto. No TLS exceptions or secure-origin overrides.
    verifier = page
    public = verifier.evaluate("""async () => {
      const pair = await crypto.subtle.generateKey({name:"RSA-OAEP",modulusLength:2048,
        publicExponent:new Uint8Array([1,0,1]),hash:"SHA-256"},false,["encrypt","decrypt"]);
      window.verifyKey = pair.privateKey;
      return btoa(String.fromCharCode(...new Uint8Array(await crypto.subtle.exportKey("spki",pair.publicKey))));
    }""")
    page = browser.new_page(viewport={"width": 360, "height": 780})
    page.set_default_timeout(4000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.expose_function("manage", manage)
    page.route(
        "**/*",
        lambda route: route.fulfill(
            content_type="text/html",
            body="<withings-local-manager></withings-local-manager>",
        ),
    )
    page.goto("http://panel.test/")
    assert page.evaluate("!isSecureContext && !crypto.subtle")
    page.add_script_tag(path=str(component / "panel.js"))
    page.evaluate(
        """spki => {
      const original=window.manage;
      window.ops=[];
      window.manage=async msg => {
        if (JSON.stringify(msg).includes("Z".repeat(32))) throw Error("unsealed field");
        if (msg.type !== "withings_local_manager/association") return original(msg);
        window.ops.push(msg.action);
        if (msg.action === "prepare") return {token:"once",public:spki};
        if (!msg.confirmed || msg.token !== "once") throw Error("invalid token");
        window.envelope=msg.envelope;
        return {source:"stored"};
      };
    }""",
        public,
    )
    permissions.update(key_source="firmware")
    language("cs")
    click("device")
    page.locator("#scale-key summary").wait_for()
    assert not page.locator("#trust-http").is_visible()
    page.locator("#scale-key summary").click()
    page.get_by_text("Připojení přes HTTP", exact=True).wait_for()
    trust = page.locator("#trust-http")
    field_key = page.locator("#association")
    assert (
        not trust.is_checked()
        and not field_key.is_visible()
        and field_key.is_disabled()
    )
    fits()
    trust.check()
    field_key.fill("Z" * 32)
    trust.uncheck()
    assert field_key.input_value() == ""
    trust.check()
    field_key.fill("Z" * 32)
    click("save-association")
    page.get_by_role("dialog").get_by_text("Původní klíč", exact=False).wait_for()
    page.keyboard.press("Escape")
    page.get_by_role("dialog").wait_for(state="detached")
    assert (
        not page.evaluate("window.ops")
        and not trust.is_checked()
        and field_key.is_disabled()
    )
    language("en")
    page.get_by_text("Connected over HTTP", exact=True).wait_for()
    trust.check()
    field_key.fill("Z" * 32)
    click("save-association")
    page.get_by_role("dialog").get_by_role("button", name="Save to ESP32").click()
    page.get_by_text("Key stored on ESP32", exact=True).wait_for()
    assert not trust.is_checked() and field_key.input_value() == ""
    assert page.evaluate("window.ops") == ["prepare", "save"]
    assert verifier.evaluate(
        """async sealed => {
      const plain = await crypto.subtle.decrypt({name:"RSA-OAEP"},window.verifyKey,
        Uint8Array.from(atob(sealed),c=>c.charCodeAt(0)));
      return new TextDecoder().decode(plain)==="Z".repeat(32);
    }""",
        page.evaluate("window.envelope"),
    )
    page.evaluate(
        "() => { crypto.getRandomValues = () => { throw Error('RNG unavailable'); }; }"
    )
    trust.check()
    field_key.fill("Z" * 32)
    click("save-association")
    page.get_by_role("dialog").get_by_role("button", name="Save to ESP32").click()
    page.get_by_text("Could not encrypt", exact=False).wait_for()
    assert page.evaluate("window.ops") == ["prepare", "save", "prepare"]
    assert not trust.is_checked() and field_key.input_value() == ""
    print("PASS M23 HTTP consent, cancellation, OAEP interoperability, RNG failure")
    assert not errors, errors
    browser.close()
    print(
        "PASS mobile and desktop, M12 inspection, M13 first reading, secret handling and card YAML"
    )
