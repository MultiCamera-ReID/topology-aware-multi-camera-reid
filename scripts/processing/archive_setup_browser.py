"""Run only on an isolated instance with a disposable archive mount."""

import argparse
import os
import shutil
from pathlib import Path
from time import time
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--url", required=True)
parser.add_argument("--archive", type=Path, required=True)
parser.add_argument("--clip", type=Path, required=True)
args = parser.parse_args()
name = "r9d-" + uuid4().hex[:8]
root = args.archive / name
root.mkdir()
for channel in ("east", "west", "entrance"):
    path = (
        root
        / channel
        / ("unknown.mp4" if channel == "entrance" else "2026-12-25_124604.mp4")
    )
    path.parent.mkdir()
    shutil.copyfile(args.clip, path)
    os.utime(path, (time() - 600, time() - 600))

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge")
    page = browser.new_page(viewport={"width": 1366, "height": 768})
    page.set_default_timeout(16000)
    expect.set_options(timeout=16000)

    def button(label):
        return page.get_by_role("button", name=label, exact=True)

    def click(label):
        button(label).click()

    def read(endpoint=""):
        r = page.request.get(api + endpoint)
        assert r.ok, r.text()
        return r.json()

    page.on("pageerror", lambda error: print("Page error", error))
    try:
        page.goto(args.url + "/registry")
        if page.request.get(args.url + "/v2/sites").json():
            click("Site administration")
            click("New site")
        else:
            expect(page.get_by_text("Set up your first site")).to_be_visible()
            print("No sites at startup")
        page.get_by_label("Site name", exact=True).fill(name)
        page.get_by_label("Time zone", exact=True).fill("Asia/Kolkata")
        expect(button("Create site")).to_be_disabled()
        page.get_by_role("checkbox", name="My recordings use").check()
        click("Create site")
        page.wait_for_url("**/registry?site=*")
        api = args.url + "/v2/sites/" + page.url.split("site=")[1]
        print("Site", api)
        click("Browse folder")
        click(name)
        click("Use this folder")
        click("Scan folder")
        expect(page.get_by_text("2 selected to connect")).to_be_visible()
        expect(page.get_by_text("3 cameras found", exact=False)).to_be_visible()
        click("Connect and start indexing")
        expect(page.get_by_text("2 recordings connected.", exact=True)).to_be_visible()
        first = read()
        assert len(first["cameras"]) == 2
        page.get_by_label("Recording start override").fill("2026-12-25T12:46:04")
        page.get_by_label("Include in registration").check()
        click("Connect and start indexing")
        expect(page.get_by_text("1 recording connected.", exact=True)).to_be_visible()
        expect(button("Add folder")).to_be_visible()
        assert len(read()["cameras"]) == 3
        expect(page.get_by_role("switch")).to_have_count(3)
        switch = page.get_by_role("switch").first
        switch.click()
        expect(switch).not_to_be_checked()
        ids = {c["id"] for c in read()["cameras"]}
        for _ in range(120):
            schedules = read("/indexing-schedules")
            if len(schedules) == 3:
                break
            page.wait_for_timeout(250)
        assert len(schedules) == 3 and all(i["automatic"] for i in schedules), schedules
        print("Verified automatic schedules and correction")
        page.get_by_text("Folder details and history", exact=True).click()
        click("Rescan folder")
        expect(button("Select videos to connect")).to_be_disabled()
        click("Close")
        page.reload()
        expect(button("Add folder")).to_be_visible()
        expect(switch).not_to_be_checked()
        assert ids == {c["id"] for c in read()["cameras"]}
        offline = root.with_name(name + "-offline")
        root.rename(offline)
        try:
            page.reload()
            expect(button("Retry")).to_be_visible()
        finally:
            offline.rename(root)
        click("Retry")
        expect(button("Select videos to connect")).to_be_disabled()
        click("Close")
        expect(page.get_by_text("Connected", exact=True)).to_be_visible()
        assert ids == {c["id"] for c in read()["cameras"]}
        expect(switch).not_to_be_checked()
        print("Rescan and reconnect preserved camera IDs and pause")

        def inaccessible(route):
            response = route.fetch()
            data = response.json()
            data[0]["probe_result"] = {"readable": False}
            data[0]["probe_pending"] = False
            route.fulfill(response=response, json=data)

        def failed(route):
            response = route.fetch()
            data = response.json()
            next(row for row in data if row["state"] == "active")["state"] = "failed"
            route.fulfill(response=response, json=data)

        page.route("**/archive-setup/discovery*", inaccessible)
        page.route("**/indexing-schedules", failed)
        page.reload()
        expect(page.get_by_text("Worker access failed", exact=True)).to_be_visible()
        expect(button("Retry")).to_be_enabled()
        click("Review failed schedule")
        expect(button("Resume").first).to_be_visible()
        page.unroute("**/indexing-schedules")
        page.route("**/indexing-schedules", lambda route: route.fulfill(json=[]))
        page.reload()
        click("Choose indexing range")
        expect(page.locator(".schedule-editor select").first).to_have_value("fixed")
        expect(
            page.locator('.schedule-editor input[type="checkbox"]:checked')
        ).to_have_count(2)
        expect(switch).not_to_be_checked()
        print(
            "Simulated worker and schedule failures, fixed range excludes paused camera"
        )
    except Exception:
        print(page.locator("body").inner_text()[:1150])
        raise
    finally:
        browser.close()
