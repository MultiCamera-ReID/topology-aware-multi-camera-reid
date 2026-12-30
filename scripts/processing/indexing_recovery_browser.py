"""Exercise indexing pause and recovery on an existing disposable R8b site."""

import argparse
import os
from pathlib import Path
from shutil import copy2
from time import monotonic, time
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


def until(page, read, check, timeout=90):
    deadline = monotonic() + timeout
    while True:
        value = read()
        if check(value):
            return value
        assert monotonic() < deadline, value
        page.wait_for_timeout(500)


def check_progress(page, base, site):
    """Simulate capacity and service failures without stopping a shared worker."""
    from copy import deepcopy

    api = f"{base}/v2/sites/{site}/indexing-schedules"
    workspace = page.request.get(api + "/workspace").json()
    cameras = page.request.get(api + "/coverage").json()["cameras"]
    rows = page.request.get(api).json()
    example = rows[0]
    items = []
    for index in range(22):
        row = deepcopy(cameras[0])
        row.update(camera_id=str(index), name=f"Channel {index}", paused=index == 1,
                   eligible_seconds=100 if index < 2 else 0,
                   searchable_seconds=60 if index == 0 else 0, gap_seconds=0,
                   latest_searchable=None, source_unavailable=False)
        items.append(row)
    example.update(camera_id="0", state="active", running=1, done=0, failed=0)
    workspace.update(paused=False, registering=False)
    workspace["workers"]["recent_workers"] = 1
    workspace["volume"]["paused"] = False
    workspace["registering"] = True
    items[0]["eligible_seconds"] = items[1]["eligible_seconds"] = 0
    items[0]["searchable_seconds"] = 0
    page.route(api + "/workspace", lambda route: route.fulfill(json=workspace))
    page.route(api + "/coverage", lambda route: route.fulfill(json={"cameras": items}))
    page.route(api, lambda route: route.fulfill(json=[example]))
    page.goto(f"{base}/registry?site={site}#indexing")
    panel = page.locator("#indexing")
    expect(panel.get_by_text("Registering recordings", exact=True)).to_be_visible()
    expect(panel.get_by_role("progressbar", name="Searchable archive coverage")).to_have_count(0)
    nav = page.locator(".arc aside")
    nav.get_by_role("link", name="Coverage", exact=True).click()
    workspace["registering"] = False
    items[0].update(eligible_seconds=100, searchable_seconds=60)
    items[1]["eligible_seconds"] = 100
    nav.get_by_role("link", name="Setup", exact=True).click()
    expect(panel.get_by_text("30% searchable", exact=True)).to_be_visible(timeout=16000)
    expect(panel.get_by_text("Preparing first segment", exact=True)).to_be_visible()
    panel.get_by_role("button", name="Manage several cameras").click()
    panel.get_by_role("button", name="Select all matching").click()
    expect(panel.get_by_text("22 selected", exact=True)).to_be_visible()
    for count in [8, 6]:
        panel.get_by_role("button", name="Next page").click()
        expect(panel.get_by_role("switch")).to_have_count(count)
        expect(panel.get_by_role("checkbox", checked=True)).to_have_count(count)
    panel.get_by_role("button", name="Previous page").click()
    panel.get_by_role("button", name="Previous page").click()
    for state in ["Processor offline", "Paused for low space", "Folder unavailable",
                  "Needs attention", "Up to date"]:
        nav.get_by_role("link", name="Coverage", exact=True).click()
        workspace["workers"]["recent_workers"] = int(state != "Processor offline")
        workspace["volume"]["paused"] = state == "Paused for low space"
        items[0]["source_unavailable"] = state == "Folder unavailable"
        example["state"] = "failed" if state == "Needs attention" else "active"
        if state == "Up to date":
            items[0]["searchable_seconds"] = 100
        nav.get_by_role("link", name="Setup", exact=True).click()
        expect(panel.locator(".index-camera").first.get_by_text(state, exact=True)).to_be_visible(timeout=16000)
    expect(panel.get_by_text("50% searchable", exact=True)).to_be_visible()
    print("22-camera paging, coverage, processor, disk, source and failure displays passed.")


def check_folder_recovery(page, api, archive, site):
    """Unplug only the second fixture source and restore it even on failure."""
    import re

    setup = api + "/archive-setup/discovery"
    source = next(row for row in page.request.get(setup).json() if row["root"].endswith("/two"))
    root = source["root"]
    assert re.fullmatch(r"/archive/r8b-qa-[a-f0-9]{8}/two", root)
    folder = archive / root.removeprefix("/archive/")
    assert folder.resolve() == archive.resolve() / folder.parent.name / "two"
    assert all(item["settings"]["root"] != root or item["id"] == source["source_id"]
               for item in site["sources"])
    assert source["enabled"]
    moved = folder.with_name("offline-" + uuid4().hex)

    def check(unavailable):
        response = page.request.put(setup + "/" + source["source_id"], data={"enabled": True})
        assert response.ok, response.text()
        def read():
            return page.request.get(api + "/indexing-schedules/coverage").json()["cameras"]
        rows = until(page, read, lambda rows: any(row["root"] == root for row in rows)
                     and all(row["source_unavailable"] == unavailable
                             for row in rows if row["root"] == root))
        assert all(not row["source_unavailable"] for row in rows if row["root"] != root)

    folder.rename(moved)
    try:
        check(True)
    finally:
        moved.rename(folder)
    check(False)
    print("Folder loss was confined to its own cameras and cleared on reconnection.")


def run(page, args):
    base = args.url.rstrip("/")
    api = f"{base}/v2/sites/{args.site}"
    site = until(page, lambda: page.request.get(api), lambda response: response.ok, timeout=40).json()
    assert all(source["settings"]["root"].startswith("/archive/r8b-qa-")
               for source in site["sources"]) and site["sources"], "Use a disposable R8b site."
    if args.phase == "display":
        return check_progress(page, base, args.site)
    if args.phase == "folder":
        return check_folder_recovery(page, api, args.archive, site)
    schedule_url = api + "/indexing-schedules"
    coverage = lambda: page.request.get(schedule_url + "/coverage").json()["cameras"]
    schedules = lambda: page.request.get(schedule_url).json()
    workspace = lambda: page.request.get(schedule_url + "/workspace").json()
    page.goto(f"{base}/registry?site={args.site}#indexing")
    panel = page.locator("#indexing")
    nav = page.locator(".arc aside")
    cam1 = next(row for row in coverage() if row["name"] == "cam_1")
    switch = panel.get_by_role("switch", name="Index cam_1", exact=True)
    expected_total = sum(row["eligible_seconds"] for row in coverage())
    expect(panel.get_by_role("progressbar", name="Searchable archive coverage")).to_have_attribute(
        "max", str(int(expected_total))
    )
    if args.phase == "verify":
        row = until(page, coverage, lambda rows: any(
            item["name"] == "cam_1" and item["eligible_seconds"] >= 36
            and item["searchable_seconds"] == item["eligible_seconds"] for item in rows
        ), timeout=240)
        total = sum(item["eligible_seconds"] for item in row)
        ready = sum(item["searchable_seconds"] for item in row)
        assert 0 < ready < total and any(item["paused"] for item in row)
        expect(panel.get_by_text(f"{int(100 * ready / total)}% searchable", exact=True)).to_be_visible(timeout=15000)
        before = {item["id"]: item["jobs"] for item in schedules()}
        plan = page.request.post(api + "/search-plans", data={
            "prompt": "a person wearing a red shirt",
            "window": {"start": "2026-12-25T12:46:04", "end": "2026-12-25T12:46:16",
                       "timezone": "Asia/Kolkata"},
            "overrides": ["time"],
        })
        assert plan.ok, plan.text()
        review = plan.json()["processing"]
        counts = review["work_counts"]
        assert counts["cached"] > 0 and counts["shared"] == counts["to_queue"] == 0
        result = page.request.post(
            api + "/search-plans/" + review["plan_id"] + "/submit",
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert result.ok, result.text()
        assert result.json()["indexed_only"] and result.json()["status"] == "partial"
        assert before == {item["id"]: item["jobs"] for item in schedules()}
        print(f"Verified {ready}/{total} searchable seconds and partial indexed-only search.")
    elif args.phase == "pause":
        if switch.is_checked():
            switch.click()
        expect(switch).not_to_be_checked()
        if not workspace()["paused"]:
            panel.get_by_role("button", name="Pause all", exact=True).click()
        expect(panel.get_by_role("button", name="Resume all", exact=True)).to_be_visible()
        nav.get_by_role("link", name="Coverage", exact=True).click()
        nav.get_by_role("link", name="Setup", exact=True).click()
        expect(switch).not_to_be_checked()
        before = {row["id"]: row["jobs"] for row in schedules()}
        binding = next(b for b in site["bindings"] if b["camera_id"] == cam1["camera_id"])
        source = next(s for s in site["sources"] if s["id"] == binding["source_id"])
        relative = Path(source["settings"]["root"].removeprefix("/archive/")) / binding["channel"]
        # Unknown filename time keeps the scanner from guessing. The explicit
        # start is older than the existing schedule's first recording.
        filename = "r8c-early-" + uuid4().hex[:8] + ".mp4"
        target = args.archive / relative / filename
        copy2(args.sample, target)
        os.utime(target, (time() - 300, time() - 300))
        mirror = args.worker_archive / relative / filename
        if target.resolve() != mirror.resolve():
            copy2(target, mirror)
            stat = target.stat()
            os.utime(mirror, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            assert mirror.stat().st_mtime_ns == stat.st_mtime_ns
        scan = page.request.post(api + "/archive-setup/scan", data={"root": source["settings"]["root"]})
        assert scan.ok, scan.text()
        file = next(f for f in scan.json()["files"] if f["relative_path"].endswith(filename))
        mapping = next(m for m in scan.json()["cameras"] if m["folder"] == file["folder"])
        result = page.request.post(
            api + "/archive-setup/imports",
            data={
                "root": scan.json()["root"], "filename_time_format": "auto",
                "mappings": [{"folder": mapping["folder"], "name": mapping["name"],
                              "camera_id": mapping["camera_id"]}],
                "files": [{"channel": file["folder"], "relative_path": file["relative_path"],
                           "observed_bytes": file["observed_bytes"],
                           "observed_modified_ns": file["observed_modified_ns"],
                           "starts_at": "2026-12-24T12:46:04+05:30"}],
            },
        )
        assert result.ok, result.text()
        job_id = result.json()["id"]
        job = until(page, lambda: page.request.get(api + "/archive-setup/imports").json(),
                    lambda jobs: any(j["id"] == job_id and j["done"] == j["item_count"] for j in jobs))
        assert not next(j for j in job if j["id"] == job_id)["failures"]
        assert page.request.post(schedule_url + "/tick").json()["windows_queued"] == 0
        assert {row["id"]: row["jobs"] for row in schedules()} == before
        row = next(row for row in schedules() if row["camera_id"] == cam1["camera_id"])
        assert row["start_after"].startswith("2026-12-24"), row
        print("Site and camera pause held during registration of earlier footage.", flush=True)
    elif args.phase == "resume":
        expect(panel.get_by_role("button", name="Resume all", exact=True)).to_be_visible()
        expect(switch).not_to_be_checked()
        cam1_jobs = sum(row["jobs"] for row in schedules() if row["camera_id"] == cam1["camera_id"])
        panel.get_by_role("button", name="Resume all", exact=True).click()
        expect(panel.get_by_role("button", name="Pause all", exact=True)).to_be_visible()
        assert page.request.post(schedule_url + "/tick").ok
        assert sum(row["jobs"] for row in schedules() if row["camera_id"] == cam1["camera_id"]) == cam1_jobs
        switch.click()
        expect(switch).to_be_checked()
        page.request.post(schedule_url + "/tick")
        until(page, schedules, lambda rows: sum(row["jobs"] for row in rows
              if row["camera_id"] == cam1["camera_id"]) > cam1_jobs, timeout=120)
        print("Restart preserved both pauses. Resume all respected the camera pause, and enabling it queued the older clip.", flush=True)
    else:
        expect(panel.get_by_role("button", name="Resume all", exact=True)).to_be_visible()
        expect(switch).not_to_be_checked()
        panel.get_by_role("button", name="Resume all", exact=True).click()
        expect(panel.get_by_role("button", name="Pause all", exact=True)).to_be_visible()
        assert page.request.post(schedule_url + "/tick").ok
        assert next(row for row in coverage() if row["name"] == "cam_1")["paused"]
        switch.click()
        expect(switch).to_be_checked()
        def finished():
            assert page.request.post(schedule_url + "/tick").ok
            return next(row for row in coverage() if row["name"] == "cam_1")
        final = until(page, finished, lambda row: row["eligible_seconds"] == row["searchable_seconds"], timeout=240)
        assert final["eligible_seconds"] >= 36
        print("Resumed after restart and verified searchable footage including the late arrival.", final)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:5177")
    parser.add_argument("--site", required=True)
    parser.add_argument("--phase", choices=["pause", "resume", "recover", "display", "verify", "folder"], required=True)
    parser.add_argument("--archive", type=Path, default=Path("archive"))
    parser.add_argument("--worker-archive", type=Path, default=Path("artifacts/r0-preview/worker-archive"))
    parser.add_argument("--sample", type=Path,
                        default=Path("archive/r6c-update-qa-b126bd45/cam_0/2026-12-25_124604.mp4"))
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        run(page, args)
