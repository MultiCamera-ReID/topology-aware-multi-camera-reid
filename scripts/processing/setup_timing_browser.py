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
    workspace["progress"]["current"] = [job]
    page.route(root + "/workspace", lambda route: route.fulfill(json=workspace))
    page.reload()
    panel = page.locator(".index-live-job")
    panel.locator("summary").click()
    expect(panel.get_by_text("Running", exact=True)).to_be_visible()
    job.update(stage="semantic", finished={"tracking": 233, "appearance": 219})
    page.reload()
    panel.locator("summary").click()
    print(width, panel.inner_text())
    expect(panel.get_by_text("Done in 3m 53s", exact=True)).to_be_visible()
    expect(panel.get_by_text("Done in 3m 39s", exact=True)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert not errors, errors
    print("Setup checks passed", width)
    page.close()


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="msedge")
    for width in (1440, 390):
        check(browser, width)
    browser.close()
