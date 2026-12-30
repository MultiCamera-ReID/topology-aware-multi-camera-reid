"""Check History filters and page restoration on the eight-camera preview."""

import argparse
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument("--site", required=True)
parser.add_argument("--url", default="http://127.0.0.1:5177")
args = parser.parse_args()
endpoint = f"{args.url}/v2/sites/{args.site}/investigations"


def check(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 900})
    expect.set_options(timeout=15000)
    page.goto(f"{args.url}/history?site={args.site}")
    cards = page.locator(".history-card")
    expect(cards).to_have_count(25)
    page.get_by_role("button", name="Next", exact=True).click()
    expect(page.get_by_text("Page 2", exact=True)).to_be_visible()
    link = cards.last.get_by_role("link", name="View results")
    link.scroll_into_view_if_needed()
    scroll_before = page.evaluate("window.scrollY")
    link.click()
    page.go_back()
    expect(page.get_by_text("Page 2", exact=True)).to_be_visible()
    page.wait_for_function(
        "(before) => Math.abs(window.scrollY - before) < 5", arg=scroll_before
    )

    page.get_by_role("button", name="Clear filters").click()
    page.get_by_text("More filters", exact=True).click()
    page.get_by_label("Search type").select_option("image")
    with page.expect_response(
        lambda response: (
            response.url.startswith(endpoint) and "mode=image" in response.url
        )
    ) as filtered:
        page.get_by_role("button", name="Apply filters").click()
    rows = filtered.value.json()
    assert rows and all(row["input_mode"] == "image" for row in rows)
    assert parse_qs(urlparse(filtered.value.url).query)["mode"] == ["image"]
    expect(page.get_by_text("Search by photo", exact=True).first).to_be_visible()
    expect(cards.first.get_by_text("Recorded footage", exact=True)).to_be_visible()
    expect(cards.first.get_by_text("Search submitted", exact=True)).to_be_visible()
    page.get_by_role("button", name="Saved journeys", exact=True).click()
    page.get_by_role("button", name="Clear filters").click()
    page.get_by_role("button", name="Saved journeys", exact=True).click()
    journey = page.get_by_role("link", name="Open saved journey").first
    expect(journey).to_be_visible()
    journey.click()
    expect(
        page.get_by_role("heading", name="Saved journey", exact=True)
    ).to_be_visible()
    page.go_back()
    expect(page.get_by_role("button", name="Saved journeys")).to_have_attribute(
        "aria-pressed", "true"
    )

    # Intercept changes on the real UI. The database regression verifies persistence.
    original = page.request.get(endpoint + "?journeys=true").json()[0]
    record = dict(original)
    page.route(endpoint + "?*", lambda route: route.fulfill(json=[record]))

    def save(route):
        payload = route.request.post_data_json
        assert payload["version"] == record["version"]
        record.update(
            name=payload["name"],
            pinned=payload["pinned"],
            version=record["version"] + 1,
        )
        route.fulfill(json={key: record[key] for key in ("name", "pinned", "version")})

    page.route(endpoint + "/*/metadata", save)
    cards.first.get_by_role("button", name="Rename").click()
    page.get_by_label("Investigation name").fill("Review by the stairs")
    page.get_by_role("button", name="Save name").click()
    expect(
        cards.first.get_by_role("heading", name="Review by the stairs")
    ).to_be_visible()
    cards.first.get_by_role("button", name="Pin search").click()
    expect(cards.first.get_by_role("button", name="Unpin search")).to_have_attribute(
        "aria-pressed", "true"
    )
    assert record["prompt"] == original["prompt"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    print(f"History workflow passed at {width}px")
    page.close()


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="msedge")
    for width in (1440, 390):
        check(browser, width)
    browser.close()
