"""Exercise the UI preview without any application data requests."""

import os

from playwright.sync_api import expect, sync_playwright


def check(page):
    calls = []
    page.on(
        "request",
        lambda r: calls.append(r.url) if r.resource_type in ("fetch", "xhr") else None,
    )
    page.set_default_timeout(4000)
    page.goto(
        os.getenv("SCOUT_WEB_URL", "http://127.0.0.1:5173/").rstrip("/")
        + "/search?demo=1"
    )

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    def fits():
        assert page.evaluate(
            "document.documentElement.scrollWidth<=innerWidth"
        ), page.url

    def pending(label):
        click(label)
        expect(page.get_by_role("dialog")).to_contain_text("Yet to be developed")
        click("Got it")

    fits()
    page.locator("textarea").fill("red shirt")
    pending("Search people")
    click("Image")
    page.locator(".pv-drop").click()
    click("Got it")
    click("Text")
    click("No match")
    expect(page.locator(".pv-empty")).to_be_visible()
    click("Gallery")
    page.locator(".pv-card").nth(1).click()
    click("All detections")
    fits()
    click("Lock Person 27")
    click("Person Map")
    expect(page.locator(".pv-mini")).to_have_count(2)
    fits()
    click("East hall to Courtyard")
    expect(page.locator(".pv-inspect")).to_contain_text("Gap")
    click("Export journey")
    fits()
    pending("Create export")
    click("Back")
    click("Back")
    click("Unlock Person 27")
    click("Back")
    expect(page.locator("textarea")).to_have_value("red shirt")
    page.get_by_role("link", name="Camera Map").click()
    click("Floor plan")
    click("Edit")
    fits()
    pending("Upload floor plan")
    click("Scoring")
    pending("Compare rankings")
    assert not page.get_by_role("link", name="Release rehearsal").count()
    assert not page.get_by_role("link", name="Run explorer").count()
    assert not calls, calls


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        for width in (1440, 390, 320):
            check(browser.new_page(viewport=dict(width=width, height=900)))
        browser.close()
        print("Preview walkthrough passed with no data requests")
