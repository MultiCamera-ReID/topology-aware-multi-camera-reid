"""Check readable coverage, time filters and unavailable sources in Edge."""

import argparse

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--site", required=True)
parser.add_argument("--url", default="http://127.0.0.1:5177")
args = parser.parse_args()


def check(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.set_default_timeout(12000)
    api = f"{args.url}/v2/sites/{args.site}/archive"
    payload = page.request.get(api).json()
    page.goto(f"{args.url}/coverage?site={args.site}")
    overview = page.get_by_role("region", name="Coverage overview")
    expect(overview.get_by_text("Can search")).to_be_visible()
    expect(page.get_by_role("list", name="Coverage legend")).to_be_visible()
    expect(page.get_by_text("Recorded hours", exact=False)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")

    camera = page.locator(".coverage-camera").first
    camera.locator("summary").click()
    expect(
        camera.get_by_role("link", name="Search this interval").first
    ).to_be_visible()
    page.get_by_role("button", name="Show full day", exact=True).click()
    expect(
        camera.locator(".coverage-intervals").get_by_text("No recording").first
    ).to_be_visible()
    page.get_by_role("button", name="Show recorded hours", exact=True).click()

    page.get_by_text("More filters", exact=True).click()
    page.get_by_label("Footage status").select_option("recorded")
    expect(page.locator(".coverage-camera").first).to_contain_text("watch only")
    page.get_by_label("Filter cameras").fill("no such camera")
    expect(page.get_by_text("No cameras match these filters.")).to_be_visible()
    page.get_by_role("button", name="Clear filters").click()

    page.get_by_label("Filter by minute").fill("12:43")
    expect(
        page.locator(".coverage-range").get_by_text("Selected minute", exact=False)
    ).to_be_visible()
    expect(page.get_by_text("Counts reflect the selected minute.")).to_be_visible()
    page.get_by_role("button", name="Clear time filter").click()
    expect(page.get_by_text("Recorded hours", exact=False)).to_be_visible()

    camera_id = payload["recordings"][0]["camera"]
    modified = dict(
        payload,
        recordings=[
            dict(row, issue="Test recording cannot be opened")
            if row["camera"] == camera_id
            else row
            for row in payload["recordings"]
        ],
    )
    page.route(api, lambda route: route.fulfill(json=modified))
    page.reload()
    page.get_by_text("More filters", exact=True).click()
    page.get_by_label("Footage status").select_option("unavailable")
    expect(page.locator(".coverage-camera")).to_have_count(1)
    camera.locator("summary").click()
    expect(camera.get_by_text("Test recording cannot be opened").first).to_be_visible()
    expect(camera.get_by_role("link", name="Search this interval")).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    page.close()
    print(f"Coverage navigation and unavailable states passed at {width}px")


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="msedge")
    for width in (1440, 390):
        check(browser, width)
    browser.close()
