"""Exercise confirmed storage operations on the isolated R8c Compose project."""

import argparse
import hashlib
import os
from pathlib import Path
from shutil import copyfile
from datetime import datetime, timedelta
from time import monotonic, time
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


def wait(page, read, predicate, timeout=90):
    deadline = monotonic() + timeout
    while True:
        value = read()
        if predicate(value):
            return value
        assert monotonic() < deadline, value
        page.wait_for_timeout(350)


def checked(response):
    assert response.ok, response.text()
    return response.json()


def check_storage_status(page, base, site):
    url = f"{base}/v2/sites/{site}/cache"
    data = checked(page.request.get(url))
    original_limit = data["policy"]["max_bytes"]
    state = {"fail": False}
    page.route(url, lambda route: route.fulfill(
        status=503, json={"detail": "Test read failure"}
    ) if state["fail"] else route.fulfill(json=data))
    data["volume"].update(paused=False, free_bytes=10 * 1024**3)
    data["usage"].update(total_bytes=original_limit - 1024**2, unmeasured_crops=0)
    page.goto(f"{base}/storage?site={site}")
    panel = page.get_by_role("region", name="Storage readiness")
    refresh = panel.get_by_role("button", name="Refresh storage")
    expect(panel.get_by_role("heading", name="Space available for indexing")).to_be_visible()
    expect(panel.get_by_role("progressbar")).to_have_count(1)
    expect(page.get_by_label("Index budget in MiB")).to_be_hidden()
    expect(page.get_by_role("button", name="Preview cleanup")).to_be_hidden()

    data["usage"]["total_bytes"] = original_limit
    refresh.click()
    expect(panel.get_by_role("heading", name="Search data has reached the site budget")).to_be_visible()
    panel.get_by_role("button", name="Review cleanup options").click()
    expect(page.get_by_role("button", name="Preview cleanup")).to_be_visible()
    page.get_by_role("button", name="Preview cleanup").click()
    expect(page.get_by_text("links to removed previews", exact=False)).to_be_visible()
    page.get_by_role("button", name="Cancel cleanup").click()
    expect(page.get_by_role("button", name="Confirm cleanup")).to_be_hidden()
    assert checked(page.request.get(url))["policy"]["max_bytes"] == original_limit

    data["volume"].update(paused=True, free_bytes=data["volume"]["reserve_bytes"] // 2)
    # The budget action replaces the refresh button. Reload for a new disk reading.
    page.reload()
    expect(panel.get_by_role("heading", name="Indexing paused for low disk space")).to_be_visible()
    expect(panel.get_by_role("button", name="Review cleanup options")).to_be_hidden()
    data["volume"].update(paused=False, free_bytes=None)
    refresh.click()
    expect(panel.get_by_role("heading", name="Storage capacity unconfirmed")).to_be_visible()
    expect(panel.get_by_text("Reading unavailable", exact=True)).to_be_visible()
    state["fail"] = True
    refresh.click()
    expect(panel.get_by_role("alert")).to_have_text("Storage readings could not be refreshed. Try again.")
    expect(panel.get_by_role("progressbar")).to_be_hidden()
    state["fail"] = False
    data["volume"]["free_bytes"] = 10 * 1024**3
    data["usage"]["total_bytes"] = original_limit - 1024**2
    refresh.click()
    expect(panel.get_by_role("heading", name="Space available for indexing")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    print("Healthy, budget exhausted, low disk, unavailable, failed and retried readings passed.")


def run(page, base, worker, site, phase):
    assert base == "http://127.0.0.1:5192" and worker == "http://127.0.0.1:8052"
    api = f"{base}/v2/sites/{site}"
    cache = api + "/cache"
    read = page.request.get
    post = page.request.post
    registry = checked(read(api))
    sources = {source["id"]: source["settings"]["root"] for source in registry["sources"]}
    assert sources and all(root.startswith("/archive/r8b-qa-") for root in sources.values())
    if phase == "display":
        return check_storage_status(page, base, site)
    binding = next(row for row in registry["bindings"]
                   if row["channel"] == "cam_0" and sources[row["source_id"]].endswith("/one"))
    camera = binding["camera_id"]
    plan = {"camera_id": camera, "action": "clear"}
    schedules = api + "/indexing-schedules"
    coverage = lambda: checked(read(schedules + "/coverage"))["cameras"]
    selected = lambda rows: next(row for row in rows if row["camera_id"] == camera)
    initial = coverage()
    pinned_map = checked(read(api + "/topology/search"))
    reviews = checked(read(api + "/topology/history"))
    others = {row["camera_id"]: row["searchable_seconds"] for row in initial if row["camera_id"] != camera}
    page.goto(f"{base}/storage?site={site}&camera={camera}#camera-index-reset")
    panel = page.locator("#camera-index-reset")
    expect(panel.get_by_role("combobox", name="Camera", exact=True)).to_have_value(camera)
    directory = Path(sources[binding["source_id"]].removeprefix("/")) / binding["channel"]
    root = Path("archive").resolve()
    assert directory.resolve().is_relative_to(root)
    clip = directory / "2026-12-25_124604.mp4"
    checksum = hashlib.sha256(clip.read_bytes()).digest()

    if phase == "verify":
        restored = wait(page, coverage, lambda rows: selected(rows)["searchable_seconds"]
                        == selected(rows)["eligible_seconds"], timeout=180)
        ready = selected(restored)
        assert ready["eligible_seconds"] > 12 and not ready["reset_held"]
        assert others == {row["camera_id"]: row["searchable_seconds"]
                          for row in restored if row["camera_id"] != camera}
        assert hashlib.sha256(clip.read_bytes()).digest() == checksum
        print(f"Rebuilt all {ready['searchable_seconds']:.0f} eligible seconds for the selected camera.")
        return

    if phase == "clear":
        # A changed policy invalidates an already issued manual cleanup review.
        cache_state = checked(read(cache))
        cleanup = checked(read(cache + "/cleanup-preview"))
        policy = dict(cache_state["policy"])
        del policy["updated_at"]
        checked(page.request.put(cache, data=policy))
        assert post(cache + "/cleanup", data={"review_key": cleanup["review_key"]}).status == 409
        assert post(cache + "/cleanup", data={}).status == 422
        panel.get_by_role("button", name="Preview camera reset").click()
        expect(panel.get_by_role("button", name="Confirm clear index")).to_be_visible()
        panel.get_by_role("button", name="Cancel reset").click()
        expect(panel.get_by_role("button", name="Confirm clear index")).to_have_count(0)
        assert selected(coverage())["searchable_seconds"] == selected(initial)["searchable_seconds"]
        stale = checked(post(cache + "/camera-reset/preview", data=plan))
        different = next(iter(others))
        assert post(cache + "/camera-reset", data={**plan, "camera_id": different,
                    "review_key": stale["review_key"]}).status == 409
        assert post(cache + "/camera-reset/preview", data={**plan, "camera_id": str(uuid4())}).status == 404

        # Queue a new video and hold a real worker lease without starting inference.
        added_at = datetime(2026, 12, 25, 15)
        added = directory / added_at.strftime("%Y-%m-%d_%H%M%S.mp4")
        while added.exists():
            added_at += timedelta(minutes=5)
            added = directory / added_at.strftime("%Y-%m-%d_%H%M%S.mp4")
        copyfile(clip, added)
        os.utime(added, (time() - 300, time() - 300))
        checked(page.request.put(api + "/archive-setup/discovery/" + binding["source_id"],
                                 data={"enabled": True}))
        wait(page, coverage, lambda value:
             selected(value)["eligible_seconds"] > selected(initial)["eligible_seconds"])
        assert post(cache + "/camera-reset", data={**plan, "review_key": stale["review_key"]}).status == 409
        def claim():
            checked(post(schedules + "/tick"))
            return checked(post(worker + "/v2/processing/claim",
                                data={"worker_id": "r8d-test-lease", "lease_seconds": 1800}))["work"]
        lease = wait(page, claim, bool)
        assert lease["camera_id"] == camera and lease["stage"] == "tracking"
        panel.get_by_role("button", name="Preview camera reset").click()
        expect(panel.get_by_text("1 running jobs", exact=False)).to_be_visible()
        panel.get_by_role("button", name="Confirm clear index").click()
        expect(page.get_by_text("Camera index cleared and held.", exact=False)).to_be_visible()
        response = post(worker + f"/v2/processing/{lease['work_id']}/complete", data={
            "worker_id": "r8d-test-lease", "attempt": lease["attempt"], "output_count": 0,
        })
        assert response.status == 409, response.text()
        checked(post(schedules + "/tick"))
        assert not claim()
        assert selected(coverage())["reset_held"] and selected(coverage())["searchable_seconds"] == 0
        assert page.request.put(schedules + "/pause-cameras", data={
            "camera_ids": [camera], "paused": False}).status == 409
        print("Stale review and cross-camera confirmation rejected. Clear revoked the in-flight lease.")
    else:
        checked(post(api + "/archive-setup/scan", data={"root": sources[binding["source_id"]]}))
        assert selected(initial)["reset_held"] and selected(initial)["searchable_seconds"] == 0
        assert selected(coverage())["reset_held"]
        checked(page.request.put(schedules + "/pause-site", data={"paused": True}))
        panel.get_by_role("combobox", name="Action", exact=True).select_option("rebuild")
        panel.get_by_role("button", name="Preview camera reset").click()
        panel.get_by_role("button", name="Confirm clear and rebuild").click()
        expect(page.get_by_text("Camera rebuild requested.", exact=False)).to_be_visible()
        assert checked(post(schedules + "/tick"))["windows_queued"] == 0
        assert not selected(coverage())["reset_held"]
        assert checked(read(schedules + "/workspace"))["paused"]
        checked(page.request.put(schedules + "/pause-site", data={"paused": False}))
        assert checked(post(schedules + "/tick"))["windows_queued"] in (0, 1)
        print("Restart preserved the clear. Rebuild honored the site pause and re-enabled only this camera.")
    assert hashlib.sha256(clip.read_bytes()).digest() == checksum
    assert others == {row["camera_id"]: row["searchable_seconds"] for row in coverage() if row["camera_id"] != camera}
    assert registry == checked(read(api))
    assert checked(read(api + "/topology/search")) == pinned_map
    assert checked(read(api + "/topology/history")) == reviews


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", required=True)
    parser.add_argument("--phase", required=True, choices=["clear", "rebuild", "display", "verify"])
    args = parser.parse_args()
    with sync_playwright() as browser:
        instance = browser.chromium.launch(channel="msedge")
        widths = (1440, 390) if args.phase == "display" else (1440,)
        for width in widths:
            page = instance.new_page(viewport={"width": width, "height": 900})
            run(page, "http://127.0.0.1:5192", "http://127.0.0.1:8052", args.site, args.phase)
            page.close()
