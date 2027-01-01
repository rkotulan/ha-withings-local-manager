"""Regenerate the documentation from the actual panel and fictional profiles."""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
script = root / "custom_components/withings_local_manager/panel.js"

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.getenv("TEST_BROWSER"))
    for lang in ("cs", "en"):
        page = browser.new_page(
            viewport={"width": 900, "height": 1060},
            locale="cs-CZ" if lang == "cs" else "en-GB",
        )
        page.route("**/*", lambda route: route.abort())
        page.set_content("""<style>body{margin:0;--paper-font-body1_-_font-family:Arial,sans-serif}</style>
            <withings-local-manager></withings-local-manager>""")
        page.add_script_tag(path=str(script))
        page.evaluate(
            """lang => {
          const e = document.querySelector("withings-local-manager");
          const screens = ['weight','muscle_mass','fat_mass','visceral_fat','heart_rate'];
          const profiles = [
            {id:"1",name:"Alex",initials:"ALX",height_cm:178,weight_kg:73.55,sex:"male",birth_date:"1988-04-15",screens},
            {id:"2",name:"Sam",initials:"SAM",height_cm:162,weight_kg:61.48,sex:"female",birth_date:"1991-06-03",screens:screens.slice(0,3)},
            {id:"3",name:"Robin",initials:"ROB",height_cm:172,weight_kg:69,sex:"male",birth_date:"1992-09-17",screens:['weight']}
          ];
          e.lang=e.locale=lang;
          e.data={linked:true,profiles,backups:[],sync:{status:"ack",pending:false,writes:"profiles",members:{1:"ack",2:"ack",3:"ack"}}};
          e.render();
        }""",
            lang,
        )
        page.locator("main").screenshot(path=str(root / f"docs/profiles-{lang}.png"))
        page.locator("[data-cmd=edit]").first.click()
        page.locator("form").screenshot(path=str(root / f"docs/profile-{lang}.png"))
        page.evaluate("""() => {
          const e = document.querySelector("withings-local-manager");
          e.data = {linked:false, profiles:[], backups:[], sync:{}};
          e.shadowRoot.querySelector("main").innerHTML = e.firstForm({linked:false, nodes:[]}, true);
        }""")
        page.locator("#start-source").wait_for()
        page.locator("main").screenshot(path=str(root / f"docs/setup-{lang}.png"))
        page.close()
    browser.close()
