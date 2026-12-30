"""Read-only Setup checks for an indexed site, including a simulated in-flight job."""

import argparse

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--site", required=True)
parser.add_argument("--url", default="http://127.0.0.1:5177")
args = parser.parse_args()


def check(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.set_default_timeout(25000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    root = f"{args.url}/v2/sites/{args.site}/indexing-schedules"
    workspace = page.request.get(root + "/workspace").json()
    cameras = page.request.get(root + "/coverage").json()["cameras"]
    camera = next(row for row in cameras if row["name"] == "Camera 5")
    samples = workspace["progress"]["cameras"][camera["camera_id"]]
    assert len(samples) == 3
    page.goto(f"{args.url}/registry?site={args.site}#indexing")
    row = page.locator(".index-camera").filter(has_text="Camera 5").first
    expect(row.locator(".stage-times")).to_be_hidden()
    row.locator("summary").click()
    expect(row.locator(".stage-times b")).to_have_count(3)
    for value in samples.values():
        seconds = int(value["elapsed"] + 0.5)
        assert f"{seconds // 60}m {seconds % 60:d}s" in row.inner_text()
    expect(row.get_by_role("button", name="Preview or edit camera")).to_be_visible()
    row.get_by_role("button", name="Preview or edit camera").click()
    expect(page.locator("#camera-editor")).to_have_text("Camera 5")
    expect(page.locator("#camera-editor")).to_be_visible()
    expect(page.get_by_text("Recorder sources", exact=True)).to_be_hidden()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    page.locator(".setup-management > summary").click()
    page.get_by_role("button", name="Manage several cameras").click()
    page.get_by_role("button", name="Select this page").click()
    expect(
        page.get_by_role("button", name="Assign location", exact=True)
    ).to_be_visible()
    page.get_by_role("button", name="Finish selection").click()

    job = dict(
        camera_id=camera["camera_id"],
        camera=camera["name"],
        stage="tracking",
        starts_at=workspace["archive"]["starts_at"],
        ends_at=workspace["archive"]["ends_at"],
        elapsed=8,
        finished=None,
    )
    # Supply one comparable schedule regardless of the site's real pause state.
    workspace.update(registering=False, paused=False)
    workspace["volume"]["paused"] = False
    workspace["progress"]["timings"] = {
        stage: dict(count=3, elapsed=180, footage=180)
        for stage in ("tracking", "appearance", "semantic")
    }
    sample = dict(camera, searchable_seconds=0, paused=False, reset_held=False,
                  source_unavailable=False)
    plan = page.request.get(root).json()[0]
    plan.update(camera_id=camera["camera_id"], running=1, state="active",
                start_after=job["starts_at"], end_before=job["ends_at"])
    page.route(root, lambda route: route.fulfill(json=[plan]))
    page.route(root + "/coverage", lambda route: route.fulfill(json={"cameras": [sample]}))
    workspace["workers"]["recent_workers"] = 1
    workspace["progress"]["current"] = [job]
    page.route(root + "/workspace", lambda route: route.fulfill(json=workspace))
    page.reload()
    panel = page.locator(".index-live-job")
    panel.locator("summary").click()
    expect(panel.get_by_text("Running", exact=True)).to_be_visible()
    progress = page.locator("#indexing progress").first
    baseline = progress.evaluate("bar => bar.value")
    page.locator(".index-cameras select").select_option(label="Active")
    expect(page.locator(".index-camera")).to_have_count(1)
    expect(page.locator(".index-indicator")).to_contain_text(camera["name"])
    expect(page.locator("#indexing")).to_contain_text("Estimated time left")
    workspace["progress"]["timings"]["semantic"]["count"] = 2
    job.update(stage="appearance", finished={"tracking": 233})
    expect(panel).to_contain_text("1 of 3 steps done", timeout=16000)
    assert progress.evaluate("bar => bar.value") == baseline
    expect(page.locator("#indexing")).to_contain_text("three recent samples")
    expect(page.locator("#indexing")).not_to_contain_text("Estimated time left")
    job.update(stage="semantic", finished={"tracking": 233, "appearance": 219})
    expect(panel).to_contain_text("2 of 3 steps done", timeout=16000)
    expect(panel.get_by_text("Done in 3m 53s", exact=True)).to_be_visible(timeout=16000)
    expect(panel.get_by_text("Done in 3m 39s", exact=True)).to_be_visible()
    assert progress.evaluate("bar => bar.value") == baseline
    if width == 1440:
        indicator = page.locator(".index-indicator")
        workspace["workers"]["recent_workers"] = 0
        expect(indicator).to_contain_text("Processor offline", timeout=16000)
        expect(panel).to_contain_text("Waiting for update")
        workspace["workers"]["recent_workers"] = 1
        page.route(root + "/workspace", lambda route: route.abort(), times=1)
        expect(indicator).to_contain_text("Status stale", timeout=16000)
        expect(page.locator("#indexing").get_by_text("Retry connection")).to_be_visible()
        expect(indicator).to_contain_text(camera["name"], timeout=16000)
        expect(panel.get_by_text("Running", exact=True)).to_be_visible()
        workspace["progress"]["current"] = []
        expect(panel).to_have_count(0, timeout=16000)
        assert progress.evaluate("bar => bar.value") == baseline
        sample["searchable_seconds"] = sample["eligible_seconds"]
        expect(progress).to_have_js_property("value", sample["eligible_seconds"], timeout=16000)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert not errors, errors
    print("Setup checks passed", width)
    page.close()


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="msedge")
    for width in (1440, 390):
        check(browser, width)
    browser.close()
