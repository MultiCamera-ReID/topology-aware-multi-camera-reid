"""Check readable coverage, time filters and unavailable sources in Edge."""

import argparse

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--site", required=True)
parser.add_argument("--url", default="http://127.0.0.1:5177")
args = parser.parse_args()


def nav_click(page, label):
    menu = page.get_by_role("button", name="Navigation menu")
    if menu.is_visible() and menu.get_attribute("aria-expanded") != "true":
        menu.click()
    page.locator("nav").get_by_text(label, exact=True).click()


def check(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.set_default_timeout(12000)
    api = f"{args.url}/v2/sites/{args.site}/archive"
    payload = page.request.get(api).json()
    # Background indexing can finish between runs. Keep one watch-only camera
    # in the browser response so the filter can still be exercised.
    watch_id = payload["recordings"][-1]["camera"]
    watch_fixture = dict(payload, recordings=[
        dict(row, segments=[]) if row["camera"] == watch_id else row
        for row in payload["recordings"]
    ])
    page.route(api, lambda route: route.fulfill(json=watch_fixture))
    page.goto(f"{args.url}/coverage?site={args.site}")
    overview = page.get_by_role("region", name="Coverage overview")
    expect(overview.locator(".coverage-counts button").first).to_be_visible()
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

    page.unroute(api)
    camera_id = payload["recordings"][0]["camera"]
    ids = list(dict.fromkeys(row["camera"] for row in payload["recordings"]))
    template = next(row for row in payload["recordings"] if row["segments"])
    def sample(i, camera):
        segments = [dict(segment, stages=dict(a="complete", b="complete", c="complete"))
                    for segment in template["segments"]]
        middle = page.evaluate("(r) => new Date((Date.parse(r.start)+Date.parse(r.end))/2).toISOString()", template)
        span = dict(segments[0], starts_at=template["start"], ends_at=template["end"] if i < 3 else middle)
        return dict(template, camera=camera, segments=[span], issue=None)
    fixture = [sample(i,c) for i,c in enumerate(ids)]
    page.route(api, lambda route: route.fulfill(json=dict(payload,recordings=fixture)))
    page.reload()
    cards = overview.locator(".coverage-counts button strong")
    expect(cards).to_have_text(["3","5","0","0","0"])
    overview.locator(".coverage-counts button").nth(1).click()
    expect(page.locator(".coverage-camera")).to_have_count(5)
    page.get_by_role("button", name="Clear filters").click()
    page.unroute(api)
    # Mixed sources: one overlap, one absent camera, one zero-duration clip.
    mixed = fixture[:6] + [fixture[0], dict(fixture[6], end=fixture[6]["start"])]
    page.route(api, lambda route: route.fulfill(json=dict(payload, recordings=mixed)))
    page.reload()
    expect(cards).to_have_text(["2","3","0","1","2"])
    page.unroute(api)
    schedules = api.removesuffix("/archive") + "/indexing-schedules"
    page.route(schedules+"/workspace", lambda route: route.fulfill(json={"paused": False,"volume":{"paused":False},"workers":{"recent_workers":1}}))
    page.route(schedules+"/coverage", lambda route: route.fulfill(json={"cameras":[]}))
    for state, message in [("completed","No schedule covers this time."), ("paused","Schedule paused.")]:
        plan = dict(camera_id=ids[3], state=state, start_after=template["start"], end_before=template["end"])
        page.route(schedules, lambda route: route.fulfill(json=[plan]))
        page.route(api, lambda route: route.fulfill(json=dict(payload, recordings=fixture)))
        page.reload()
        expect(cards).to_have_text(["3","5","0","0","0"])
        overview.locator(".coverage-counts button").nth(1).click()
        camera.locator("summary").click()
        expect(camera.get_by_text(message, exact=False).first).to_be_visible()
        page.unroute(schedules)
        page.unroute(api)
    target = ids[2]
    clip = dict(template, camera=target, start="2026-12-25T07:15:00Z", end="2026-12-25T07:20:00Z")
    clip["segments"] = [dict(fixture[0]["segments"][0], starts_at=clip["start"], ends_at=clip["end"])]
    page.route(api, lambda route: route.fulfill(json=dict(payload, recordings=[clip])))
    page.reload()
    expect(cards).to_have_text(["1","0","0","0","7"])
    nav_click(page, "Search")
    page.locator("textarea:visible").first.fill("original draft")
    nav_click(page, "Coverage")
    overview.locator(".coverage-counts button").nth(0).click()
    camera.locator("summary").click()
    camera.get_by_text("Search this interval", exact=True).first.click()
    from urllib.parse import parse_qs, urlsplit
    params = parse_qs(urlsplit(page.url).query)
    assert params["camera"] == [target] and params["start"] == ["2026-12-25T07:15:00.000Z"]
    assert params["end"] == ["2026-12-25T07:20:00.000Z"]
    expect(page.locator("textarea:visible").first).to_have_value("")
    expect(
        page.get_by_role(
            "button",
            name="Remove time filter: 25 Dec 2026, 12:45:00 PM to 25 Dec 2026, 12:50:00 PM Asia/Kolkata",
        )
    ).to_be_visible()
    page.unroute(api)
    page.go_back()
    nav_click(page, "Search")
    expect(page.locator("textarea:visible").first).to_have_value("original draft")
    nav_click(page, "Coverage")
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
