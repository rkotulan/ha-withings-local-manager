"""Run the real web component against the Python model, with synthetic data."""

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


def manage(msg):
    global state
    if msg["type"] == "withings_local_manager/device":
        op = msg["action"]
        operations.append(op)
        view = {
            "node": "test-proxy",
            "pair": "idle",
            "status": "seed",
            "ticket": "",
            "changes": {"edited": ["ABC"], "added": [], "removed": [], "screens": 1},
            "changed": True,
        }
        if op == "preview":
            view.update(token="test", mode="screens")
        if op == "send":
            assert msg["confirmed"] and msg["target"] == "test"
            view.update(ticket="test", status="queued")
        if op == "cancel":
            assert msg["target"] == "test"
            view.update(status="cancelled")
        if op == "pair":
            view.update(pair="pin")
        if op == "pin":
            assert msg["pin"] == "012345"
            view.update(pair="paired")
        return view
    assert msg["type"] == "withings_local_manager/manage"
    try:
        if msg["action"] != "get":
            state = transition(state, msg)
        return {**state, "linked": True}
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
    field("weight_kg", "72.5")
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
    page.get_by_text("Orientační hmotnost 72,5 kg", exact=False).wait_for()
    language("en")
    page.get_by_text("Reference weight 72.5 kg", exact=False).wait_for()
    fits()
    assert state["profiles"][0]["screens"] == [
        "weight",
        "muscle_mass",
        "fat_mass",
        "visceral_fat",
    ]
    click("edit")
    page.get_by_text("Edit profile", exact=True).wait_for()
    click("minimal")
    page.locator("[type=submit]").click()
    page.locator("[data-cmd=edit]").wait_for()
    assert state["profiles"][0]["screens"] == ["weight"]
    click("backups")
    page.get_by_text("Profile and screen backups", exact=True).wait_for()
    fits()
    click("restore")
    click("profiles")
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
    click("dev-preview")
    click("dev-send")
    page.get_by_text("Review the full list", exact=False).wait_for()
    assert operations == ["status", "preview"]
    fits()
    page.locator("#reviewed").check()
    click("dev-send")
    click("dev-cancel")
    page.get_by_text("Cancelled before writing.", exact=True).wait_for()
    click("dev-pair")
    page.locator("#pin").fill("012345")
    click("dev-pin")
    page.get_by_text("The scale confirmed pairing.", exact=True).wait_for()
    assert operations == ["status", "preview", "send", "cancel", "pair", "pin"]
    assert not errors, errors
    browser.close()
    print("PASS mobile and desktop profile / screen / backup flow")
