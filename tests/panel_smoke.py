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


def manage(msg):
    global state
    assert msg["type"] == "withings_local_manager/manage"
    try:
        if msg["action"] != "get":
            state = transition(state, msg)
        return state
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
    page.evaluate("""document.querySelector("withings-local-manager").hass={language:"cs",
      async callWS(msg){const r=await manage(msg); if(r.error)throw {code:r.error}; return r;}}""")

    def click(cmd):
        page.locator(f'[data-cmd="{cmd}"]').first.click()

    def field(name, value):
        page.locator(f'input[name="{name}"]').fill(value)

    def fits():
        assert page.evaluate(
            """() => {let e=document.querySelector('withings-local-manager');return e.scrollWidth<=e.clientWidth+1;}"""
        )

    click("add")
    fits()
    field("name", "Test <A>")
    field("initials", "abc")
    field("height_cm", "172")
    field("weight_kg", "72.5")
    click("full")
    click("down")
    page.locator("input[value=heart_rate]").uncheck()
    page.locator("[type=submit]").click()
    page.get_by_text("Test <A>", exact=False).first.wait_for()
    fits()
    assert state["profiles"][0]["screens"] == [
        "weight",
        "muscle_mass",
        "fat_mass",
        "visceral_fat",
    ]
    click("edit")
    click("minimal")
    page.locator("[type=submit]").click()
    page.locator("[data-cmd=edit]").wait_for()
    assert state["profiles"][0]["screens"] == ["weight"]
    click("backups")
    fits()
    click("restore")
    click("profiles")
    page.get_by_text("Viscerální tuk").wait_for()
    page.set_viewport_size({"width": 1080, "height": 900})
    click("backups")
    click("backup")
    page.get_by_text("Ruční", exact=False).first.wait_for()
    with page.expect_download() as downloaded:
        click("export")
    click("profiles")
    click("edit")
    click("delete")
    page.locator("[data-cmd=add]").wait_for()
    assert state["profiles"] == []
    click("backups")
    page.locator("#upload").set_input_files(downloaded.value.path())
    page.get_by_text("Profily · 1").wait_for()
    assert len(state["profiles"]) == 1
    assert not errors, errors
    browser.close()
    print("PASS mobile and desktop profile / screen / backup flow")
