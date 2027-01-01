"""M34. Synthetic BTSnoop packets through the browser worker, panel and draft code."""
import asyncio
import io
import json
import os
import struct
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from types import ModuleType, SimpleNamespace
from zoneinfo import ZoneInfo

from playwright.async_api import async_playwright

src = Path(__file__).resolve().parents[1] / "custom_components" / "withings_local_manager"
# Exercise the pure draft module without requiring HA in browser CI.
sys.modules["m34"] = ModuleType("m34")
sys.modules["m34"].__path__ = [str(src)]
from m34 import android, model

ADDRESS = "02:00:00:00:00:44"
ZONE = "Europe/Prague"
BIRTH = int(datetime(1990, 1, 1, tzinfo=ZoneInfo(ZONE)).timestamp())
START = 1750000000000
PERSON = {"id": 701, "sn": "ONE", "fn": "Fiction <A>", "bd": BIRTH, "sx": 1,
          "ht": 1.72, "wt": 63.25, "extra": "OMIT-THIS"}
OTHER = dict(PERSON, id=702, sn="TWO", fn="Example B", sx=0)
ORDER = [(66,11), (116,1), (54,16), (302,22), (118,3)]
HEADER = b"btsnoop\x00" + struct.pack(">II", 1, 1002)


async def review_checks():
    """The browser cannot override the selected scale, user bindings or preview."""
    doc = dict(at=START, identity=ADDRESS, firmware=1311,
               users=[dict({k:v for k,v in p.items() if k != "extra"}, screens=["weight"])
                      for p in (PERSON, OTHER)])
    known = list(android.profiles(doc, ZoneInfo(ZONE)).values())[0]
    original = dict(known, name="Earlier")
    base = {"profiles":[original], "users":[{"id":PERSON["id"]}]}
    extra = {}
    bridge = SimpleNamespace(info=None, data={"base":base, "archive":{}, "scale_identity":ADDRESS})
    runtime = dict(state=dict(model.initial(), profiles=[original]), bridge=bridge,
                   history=SimpleNamespace(detection=SimpleNamespace(extra=lambda:extra)))
    client = object()
    request = dict(revision=runtime["state"]["revision"], data=doc)

    def reject(expected, fn, *args):
        try:
            fn(*args)
        except model.Invalid as exc:
            assert str(exc) == expected
        else:
            raise AssertionError("Invalid change accepted")

    for modified, expected in [(dict(identity="02:00:00:00:00:11"), "wrong_scale"),
                               (dict(firmware=1000), "capture_model"),
                               (dict(firmware=0, identity="", users=[doc["users"][1]]), "wrong_scale"),
                               (dict(users=[dict(doc["users"][0], sx=True)]), "invalid")]:
        reject(expected, android.preview, runtime,dict(request,data=dict(doc,**modified)),client,ZONE)
    review = android.preview(runtime,request,client,ZONE)
    assert review["verified"] and review["rows"][0]["after"]["id"] == original["id"]
    apply = dict(revision=request["revision"], token=review["token"], confirmed=True, data={"selected":[0]})
    reject("stale",android.apply_review,runtime,apply,object())
    reject("invalid",android.apply_review,runtime,dict(apply,sync=True),client)
    reject("invalid",android.apply_review,runtime,dict(apply,data={"selected":[0,0]}),client)
    extra[OTHER["id"]] = original
    reject("stale",android.apply_review,runtime,apply,client)
    ambiguous = android.preview(runtime,request,client,ZONE)
    assert all(r["reason"] == "conflict" for r in ambiguous["rows"])
    reject("roster",android.apply_review,runtime,dict(apply,token=ambiguous["token"]),client)
    extra.clear()
    review = android.preview(runtime,request,client,ZONE)
    saved = android.apply_review(runtime,dict(apply,token=review["token"]),client)
    assert len(saved["profiles"]) == 1 and saved["profiles"][0]["name"] == PERSON["fn"]
    assert saved["profiles"][0]["id"] == original["id"] and base["profiles"][0] == original
    android.discard(runtime,review["token"])
    print("PASS M34 scale and revision binding, stable IDs, conflicts, consent and selected rows")


def tlv(tag, data=b""):
    return struct.pack(">HH", tag, len(data)) + data


def capture(people, screens=None, at=START, address=ADDRESS, handle=1, ack=True,
            broken=False, raw_users=None):
    """Assemble a complete session. Split both WPP frames and ACL packets."""
    log = bytearray()

    def frame(rx, command, payload=b""):
        message = b"\x01" + tlv(command, payload)
        for pos in range(0, len(message), 19):
            att = bytes([27 if rx else 82, 42, 0]) + message[pos:pos+19]
            l2cap = struct.pack("<HH", len(att), 4) + att
            for i in range(0, len(l2cap), 14):
                part = l2cap[i:i+14]
                h = handle | (0x1000 if i else 0x2000)
                data = b"\x02" + struct.pack("<HH", h, len(part)) + part
                stamp = at * 1000 + 0x00dcddb30f2f8000
                log.extend(struct.pack(">IIIIQ", len(data), len(data), int(rx), 0, stamp) + data)

    if address:
        ident = bytes(4) + b"\x03WBS\x11" + address.encode() + bytes(6) + struct.pack(">III",0,1311,0)
        frame(True,257,tlv(257,ident))
    payload = (b'{"status":0,"private":"DO-NOT-SEND","body":{"sp":{"users":'
               + (raw_users or json.dumps(people).encode()) + b"}}}\\0")
    for pos in range(0,len(payload),128):
        items = b""
        for k in range(pos,min(pos+128,len(payload)),64):
            block = payload[k:k+64]
            items += tlv(274,bytes([len(block)])+block)
        frame(False,269,items + (tlv(256) if pos+128>=len(payload) else b""))
    frame(True,269,b"error" if broken else b"")
    if screens is None:
        screens = [struct.pack(">IIIIBB", code,u["id"],0,0,kind,1) for code,kind in ORDER for u in people]
    for i in range(0,len(screens),8):
        items = b"".join(tlv(1302,v) for v in screens[i:i+8])
        frame(False,1292,items + (tlv(256) if i+8>=len(screens) else b""))
    if ack:
        frame(True,1292)
    return bytes(log)


def bugreport(log, last=None):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("bugreport.txt", "DO-NOT-SEND")
        if log is not None:
            z.writestr("FS/data/misc/bluetooth/logs/btsnoop_hci.log", log)
        if last:
            z.writestr("FS/data/misc/bluetooth/logs/btsnoop_hci.log.last", last,
                       compress_type=zipfile.ZIP_STORED)
    return stream.getvalue()


async def run(log=None, verify=None):
    runtime = {"state":model.initial(), "bridge":None}
    owner = object()
    sent, errors = [], []
    raw = HEADER + capture([PERSON,OTHER])
    archive = bugreport(raw,HEADER+capture([PERSON],at=START-3600000))

    async def ws(msg):
        assert msg["type"] == "withings_local_manager/manage"
        assert not msg.get("sync")
        assert "OMIT-THIS" not in str(msg) and "DO-NOT-SEND" not in str(msg)
        action = msg["action"]
        sent.append(action)
        if action == "android_preview":
            return android.preview(runtime, msg, owner, ZONE)
        if action == "android_apply":
            runtime["state"] = android.apply_review(runtime,msg,owner)
            android.discard(runtime,msg["token"])
        elif action == "android_cancel":
            android.discard(runtime,msg["token"])
        else:
            assert action == "get"
        return {**runtime["state"], "linked":False}

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(channel=os.environ.get("TEST_BROWSER"))
        page = await browser.new_page(viewport={"width":360,"height":740})
        page.set_default_timeout(5000)
        page.on("pageerror", lambda e: errors.append(type(e).__name__))

        async def route(req):
            url = req.request.url.split("?")[0]
            if url == "http://ha.test/":
                return await req.fulfill(content_type="text/html", body="<withings-local-manager></withings-local-manager>")
            if url == "http://ha.test/withings_local_manager/android.js":
                return await req.fulfill(content_type="text/javascript", path=src/"android.js")
            return await req.abort()

        await page.route("**/*",route)
        await page.goto("http://ha.test/")
        await page.expose_function("manage", ws)
        await page.add_script_tag(path=str(src/"panel.js"))
        await page.evaluate("""() => {
            window.panel=document.querySelector('withings-local-manager');
            panel.hass={language:'cs',callWS:manage};
        }""")
        await page.locator("nav [data-cmd=backups]").click()
        dialog = page.locator("dialog.capture")
        apply = dialog.locator(".primary")

        async def select(data, name="btsnoop_hci.log"):
            await page.locator("#android-log").set_input_files({
                "name":name, "mimeType":"application/octet-stream", "buffer":data})
            await dialog.wait_for()
            await apply.click()
            await dialog.locator(".member").first.wait_for()
            assert await apply.is_disabled()
            assert await dialog.evaluate("d => d.scrollWidth <= d.clientWidth+1")

        if log is not None:
            await select(log,"bugreport.zip")
            assert not runtime["state"]["profiles"]
            for field in await dialog.locator("input:enabled").all():
                await field.check()
            await apply.click()
            await dialog.wait_for(state="detached")
            verify(runtime["state"])
            assert not errors
            await browser.close()
            return

        await select(archive,"bugreport.zip")
        assert await dialog.locator("option").count() == 2
        assert await dialog.locator(".member").count() == 2
        assert "Fiction <A>" in await dialog.inner_text()
        assert "1990-01-01" in await dialog.inner_text()
        await dialog.locator("select").select_option(index=1)
        await apply.click()
        await dialog.locator(".member").first.wait_for()
        assert await dialog.locator(".member").count() == 1
        await dialog.locator(".cancel").click()
        assert not runtime["state"]["profiles"]
        await select(raw)
        await dialog.locator("input").first.check()
        await apply.click()
        await page.locator("#capture-status").get_by_text("Návrh uložen",exact=False).wait_for()
        saved = runtime["state"]
        assert saved["review_required"] and len(saved["profiles"]) == 1
        member = saved["profiles"][0]
        assert member["screens"] == list(model.SCREENS) and member["height_cm"] == 172
        assert member["sex"] == "female" and member["weight_kg"] == 63.25
        assert "extra" not in member
        await page.evaluate("() => { panel.hass={language:'en',callWS:manage}; }")
        await select(raw)
        assert await dialog.locator("input").first.is_disabled()
        assert "Unchanged" in await dialog.inner_text()
        await dialog.locator("input").last.check()
        await apply.click()
        await dialog.wait_for(state="detached")
        assert runtime["state"]["profiles"][0] == member
        assert runtime["state"]["backups"][0]["profiles"] == [member]
        assert sent.count("android_apply") == 2
        print("PASS M34 mobile CS/EN, ZIP deflate + stored, latest session, cancel, partial merge and replay")

        for bad in [raw[:-1], HEADER+capture([PERSON], ack=False),
                    HEADER+capture([PERSON],broken=True), bugreport(None),
                    HEADER+capture([PERSON,PERSON]), HEADER+capture([PERSON],[bytes(18)])]:
            await page.locator("#android-log").set_input_files({
                "name":"test.log","mimeType":"application/octet-stream","buffer":bad})
            await page.locator("#error:visible").wait_for()
            assert not await dialog.count()
            await page.evaluate("() => {panel.shadowRoot.querySelector('#error').hidden=true}")
        assert not errors, errors
        print("PASS M34 truncation, missing ACK, bad response, no log, duplicate ID and unsupported screens")
        await browser.close()


if __name__ == "__main__":
    asyncio.run(review_checks())
    asyncio.run(run())
