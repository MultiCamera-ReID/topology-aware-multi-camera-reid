"""Review indexed scope on the eight-camera preview with submission intercepted."""

import argparse

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument("--site", required=True)
parser.add_argument("--url", default="http://127.0.0.1:5177")
args = parser.parse_args()


def check(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.set_default_timeout(15000)
    expect.set_options(timeout=15000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    submissions = []

    def intercept(route):
        submissions.append(route.request.url)
        route.fulfill(status=503, json={"detail": "Test worker unavailable"})

    page.route("**/search-plans/*/submit", intercept)
    page.goto(f"{args.url}/investigate?site={args.site}")

    def button(name):
        return page.get_by_role("button", name=name, exact=True).first

    def review():
        with page.expect_response("**/search-plans") as response:
            button("Review search").click()
        assert response.value.ok, response.value.text()[:300]
        return response.value.json()

    page.locator("textarea").first.fill("a person in a blue jacket")
    button("Set date and time").click()
    button("All searchable footage").click()
    data = review()
    summary = page.locator(".review-overview")
    expect(summary).to_contain_text("8 cameras")
    coverage = data["processing"]["coverage"]
    ready = sum(row["covered_seconds"] for row in coverage)
    total = sum(row["covered_seconds"] + row["missing_seconds"] for row in coverage)
    expect(summary).to_contain_text(f"{int(ready * 100 / total)}% searchable")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    page.locator(".scope-editor summary").click()
    page.locator(".camera-checks input").first.uncheck()
    start = page.locator(".start-search")
    expect(start).to_be_disabled()
    with page.expect_response("**/scope") as revised:
        button("Save reviewed scope").click()
    reviewed_id = revised.value.json()["processing"]["plan_id"]
    expect(summary).to_contain_text("7 cameras")
    expect(start).to_be_enabled()
    assert not submissions
    start.evaluate("el=>{el.click();el.click()}")
    expect(page.get_by_role("alert").first).to_contain_text("Test worker unavailable")
    assert len(submissions) == 1
    assert submissions[0].endswith(f"/{reviewed_id}/submit")
    page.reload()
    page.locator("textarea").first.fill("a person in a blue jacket")
    button("Set date and time").click()
    inputs = page.locator("input[type=datetime-local]:visible")

    def window(begin, end):
        inputs.nth(0).fill(begin)
        inputs.nth(1).fill(end)

    window("2026-11-01T10:00", "2026-12-25T10:00")
    button("Review search").click()
    expect(page.get_by_role("alert")).to_contain_text("31 days")
    window("2026-12-24T23:50", "2026-12-25T00:05")
    empty = review()
    assert not empty["processing"]["can_submit"]
    expect(button("All searchable footage")).to_be_visible()
    button("All searchable footage").click()
    expect(start).to_be_disabled()
    button("Update proposal").click()
    expect(start).to_be_enabled()
    button("Set date and time").click()
    window("2026-12-25T12:39", "2026-12-25T12:50")
    button("Update proposal").click()
    expect(summary).to_contain_text("Search skips gaps")
    button("See excluded times").click()
    assert page.locator("details.coverage-summary").first.evaluate("el=>el.open")
    assert len(submissions) == 1 and not errors, errors
    page.reload()
    page.locator("input[type=file]").first.set_input_files(
        {"name": "corrupt.jpg", "mimeType": "image/jpeg", "buffer": b"invalid"}
    )
    expect(
        page.get_by_text("Cannot read this photo.", exact=False).first
    ).to_be_visible()
    page.locator("textarea").first.fill("a person in a blue jacket on 2026-12-24")
    button("Set date and time").click()
    button("All searchable footage").click()
    conflict = review()
    assert "time" in conflict["interpretation"]["conflicts"]
    expect(start).to_have_count(0)
    button("Use selection").click()
    button("Update proposal").click()
    expect(start).to_be_enabled()
    assert len(submissions) == 1 and not errors, errors
    print("Time, scope, gaps, invalid photo, conflicts and confirmation passed", width)
    page.close()


with sync_playwright() as driver:
    browser = driver.chromium.launch(channel="msedge")
    for width in (1440, 390):
        check(browser, width)
    browser.close()
