"""Exercise guided archive registration with disposable copies and a new site."""

import argparse
import os
import re
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic, time
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


def fixture(archive, sample, worker_archive):
    name = "r8b-qa-" + uuid4().hex[:8]
    root = archive / name
    for relative in ("one/cam_0/2026-12-25_124604.mp4",
                     "one/cam_1/2026-12-25_124604.mp4",
                     "one/2026-12-25_124604.mp4",
                     "two/cam_0/2026-12-25_124604.mp4"):
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(sample, target)
        os.utime(target, (time() - 300, time() - 300))
    growing = root / "one/cam_1/2026-12-25_130000.mp4"
    shutil.copyfile(sample, growing)
    if worker_archive is not None and archive.resolve() != worker_archive.resolve():
        shutil.copytree(root, worker_archive / name, copy_function=shutil.copy2)
    return name, growing


def run(page, base, name, growing, expect_automatic):
    api = base + "/v2/sites"
    created = page.request.post(api, data={"name": name, "timezone": "Asia/Kolkata"})
    assert created.ok, created.text()
    site = created.json()["id"]
    print(f"Disposable site {site}", flush=True)
    root = f"{api}/{site}"
    setup = root + "/archive-setup"
    page.goto(f"{base}/registry?site={site}")
    click = lambda name: page.get_by_role("button", name=name, exact=True).click()
    folder = page.get_by_label("Folder path on the PersonReId server")
    browse = page.request.get(setup + "/folders", params={"path": "/etc"})
    assert browse.status == 422
    click("Browse folder")
    click(name)
    click("one")
    click("Use this folder")
    expect(page.get_by_text(f"/archive/{name}/one",exact=True)).to_be_visible()
    # Leave the clip fresh during review. Keep the clock identical on the
    # worker mirror so automatic discovery can process it once finalized.
    assert time() - growing.stat().st_mtime < 60, "Recreate the fixture after a slow startup."
    click("Scan folder")
    expect(page.get_by_text("No camera folder found.", exact=True)).to_be_visible()
    expect(page.get_by_text("Recently modified.", exact=False)).to_be_visible()
    connect = page.get_by_role("button", name="Connect and start indexing", exact=True)
    expect(connect).to_be_enabled()
    # A manual override must supersede the parsed filename until cleared.
    override = page.locator(".guidedFiles .topologyEdge").filter(
        has_text="cam_0/2026-12-25_124604.mp4"
    ).get_by_label("Recording start override", exact=True)
    future = datetime.now(UTC) + timedelta(days=2)
    override.fill(future.strftime("%Y-%m-%dT12:00"))
    expect(connect).to_be_disabled()
    expect(page.get_by_text("One selected video starts in the future", exact=False)).to_be_visible()
    override.fill("")
    expect(connect).to_be_enabled()
    page.get_by_text("Camera names, locations and previews",exact=True).click()
    page.get_by_role("button", name="Preview first frame").first.click()
    expect(page.get_by_role("img", name="First frame from", exact=False)).to_be_visible()
    connect.click()
    page.get_by_text("Folder details and history", exact=True).click()
    expect(page.get_by_text(re.compile(r"2 registered.*0 waiting.*0 need attention"))).to_be_visible(timeout=60000)
    snapshot = page.request.get(root).json()
    ids = {entry["id"] for entry in snapshot["cameras"]}
    assert len(ids) == 2
    assert len(page.request.get(root + "/archive").json()["recordings"]) == 2

    click("Rescan folder")
    expect(page.get_by_role("button", name="Select videos to connect")).to_be_disabled()
    assert {entry["id"] for entry in page.request.get(root).json()["cameras"]} == ids
    click("Check registered files")
    expect(page.get_by_text(re.compile(r"2 checked.*0 missing.*0 changed"))).to_be_visible()
    if not expect_automatic:
        click("Check worker access")
        expect(page.get_by_text("The worker can read the registered file.")).to_be_visible(timeout=35000)

    page.locator(".setup-management > summary").click()
    click("Select matching cameras")
    page.get_by_label("Or create a location").fill("Testing lobby")
    click("Apply location to selected cameras")
    expect(page.get_by_text("Updated location for 2 cameras.")).to_be_visible()
    snapshot = page.request.get(root).json()
    locations = {entry["location_id"] for entry in snapshot["cameras"]}
    assert len(locations) == 1 and None not in locations
    assert {entry["id"] for entry in snapshot["cameras"]} == ids
    invalid = page.request.put(root + "/cameras/bulk/location", data={
        "camera_ids": [*ids, str(uuid4())],
        "new_location_name": "Must not be created",
    })
    assert invalid.status == 404
    assert len(page.request.get(root).json()["locations"]) == 1
    nav = page.locator(".arc aside")
    nav.get_by_role("link", name="Cameras", exact=True).click()
    expect(page.get_by_role("button", name="Testing lobby · Edit location").first).to_be_visible()
    nav.get_by_role("link", name="Camera map", exact=True).click()
    expect(page.get_by_role("heading", name="Testing lobby", exact=True)).to_be_visible()
    nav.get_by_role("link", name="Search", exact=True).click()
    click("Set location")
    expect(page.get_by_role("checkbox", name="Testing lobby", exact=True)).to_be_visible()
    nav.get_by_role("link", name="Setup", exact=True).click()
    page.get_by_role("button", name=re.compile(r"cam_0.*Testing lobby")).click()
    click("Preview registered footage")
    expect(page.locator("video.setupCameraPreview")).to_be_visible()

    click("Paste path")
    folder.fill(f"/archive/{name}/two")
    click("Scan folder")
    click("Connect and start indexing")
    expect(page.get_by_text(re.compile(r"1 registered.*0 waiting.*0 need attention"))).to_be_visible(timeout=60000)
    snapshot = page.request.get(root).json()
    assert len(snapshot["cameras"]) == 3
    same_channel = [row for row in snapshot["bindings"] if row["channel"] == "cam_0"]
    assert len({row["camera_id"] for row in same_channel}) == 2
    assert len({row["source_id"] for row in same_channel}) == 2
    print("R8b registration, rescan, camera preview, bulk location and recorder isolation passed", flush=True)
    if expect_automatic:
        check_automatic(page, root)


def check_automatic(page, root):
    url = root + "/indexing-schedules"
    deadline = monotonic() + 45
    while True:
        schedules = page.request.get(url).json()
        if len(schedules) == 3 and all(row["automatic"] for row in schedules):
            break
        assert monotonic() < deadline, schedules
        page.wait_for_timeout(250)
    row = next(item for item in schedules if item["state"] in {"active", "paused"})
    schedule = row["id"]
    if row["state"] == "active":
        assert page.request.post(f"{url}/{schedule}/pause").ok
    for _ in range(2):
        assert page.request.post(url + "/tick").ok
    updated = page.request.get(url).json()
    assert {row["id"] for row in updated} == {row["id"] for row in schedules}
    assert next(row for row in updated if row["id"] == schedule)["state"] == "paused"
    assert any(row["jobs"] > 0 for row in updated)
    print("R8c automatic schedules were created once and preserved a pause", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:5177")
    parser.add_argument("--archive", type=Path, default=Path("archive"))
    parser.add_argument("--worker-archive", type=Path, default=Path("artifacts/r0-preview/worker-archive"))
    parser.add_argument("--expect-automatic", action="store_true")
    parser.add_argument("--sample", type=Path,
                        default=Path("archive/r6c-update-qa-b126bd45/cam_0/2026-12-25_124604.mp4"))
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge")
        check = browser.new_page(viewport={"width": 1440, "height": 900})
        check.set_default_timeout(15000)
        run(check, args.url.rstrip("/"), *fixture(args.archive, args.sample, args.worker_archive),
            args.expect_automatic)
