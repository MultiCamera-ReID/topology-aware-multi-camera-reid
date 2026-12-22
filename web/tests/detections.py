"""Read-only browser test for the saved SCOUT validation run."""

import os

from playwright.sync_api import expect, sync_playwright


def check(page):
    base = os.getenv("SCOUT_WEB_URL", "http://127.0.0.1:5173/").rstrip("/")
    page.goto(base + "/search")
    cards = page.locator(".pv-card")
    expect(cards).to_have_count(12, timeout=30000)
    assert "SCOUT comparison" not in page.locator("select").first.inner_text()
    print(page.get_by_role("status").inner_text())
    page.get_by_label("Next people").click()
    field = page.get_by_label("Person number")
    field.fill("237")
    field.press("Enter")
    expect(cards).to_have_count(1)
    expect(cards).to_contain_text("Person 237")
    page.wait_for_function("document.querySelector('.det-photo img')?.naturalWidth>0")
    src = cards.locator("img").get_attribute("src")
    directory, crop = src.split("/crops/")
    people = page.request.get(base + directory + "/people").json()
    assert people[crop.split("/")[0]]["number"] == 237
    cards.click()
    panel = page.get_by_role("dialog", name="Person evidence")
    expect(panel.locator("h2")).to_have_text("Person 237")
    panel.locator(".crops img").first.wait_for()
    panel.get_by_text("Back to results").click()
    field.fill("999999")
    page.get_by_role("button", name="Search people").click()
    expect(page.get_by_role("status")).to_contain_text("was not found")
    page.get_by_text("Show all").click()
    expect(cards).to_have_count(12)
    page.set_viewport_size(dict(width=390, height=900))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        check(browser.new_page())
        browser.close()
        print("Recorded gallery and ID search passed")
