"""Opt-in Chrome check against the completed local SCOUT validation gallery."""

import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def check(page):
    base = os.getenv("SCOUT_WEB_URL", "http://127.0.0.1:5173").rstrip("/")
    run = next(
        r
        for r in page.request.get(base + "/v1/runs?limit=100").json()
        if r["status"] == "completed" and r["payload"]["mode"] == "saved"
    )
    page.set_default_timeout(130000)
    page.goto(base + "/search?run=" + run["id"])
    page.get_by_text("Text search ready", exact=False).wait_for()
    desc = page.locator("#person-description")
    cards = page.locator(".pv-card")
    desc.fill("person wearing a red jacket")
    page.get_by_text("Search description", exact=True).click()
    expect(cards.first).to_contain_text("Text cosine", timeout=30000)
    print("Text", cards.first.inner_text())
    cards.first.click()
    page.get_by_text("Use as search anchor", exact=True).first.click()
    expect(page.get_by_label("Use a known sighting")).to_be_checked()
    expect(desc).to_have_value("person wearing a red jacket")
    page.get_by_text("Search description", exact=True).click()
    page.get_by_text("/ Anchor camera", exact=False).wait_for()
    print("Anchored", cards.first.inner_text())
    toggle = page.get_by_label("Use map timing", exact=False)
    expect(toggle).to_be_checked()
    count = cards.count()
    toggle.uncheck()
    expect(cards).to_have_count(count)
    toggle.check()
    expect(cards).to_have_count(count)
    page.get_by_label("Use a known sighting").uncheck()
    desc.fill("person with a yellow surfboard")
    page.get_by_text("Search description", exact=True).click()
    page.get_by_text("No confident match.", exact=True).wait_for()
    expect(cards).to_have_count(0)
    page.get_by_label("Show lower-ranked").check()
    expect(cards.first).to_be_visible()
    page.get_by_text("Clear description", exact=True).click()
    path = Path("artifacts/runs/phase51_full/crops/phase51_full-c7-t1089-8787.png")
    page.locator("input[type=file]").set_input_files(str(path.resolve()))
    page.get_by_text("Full image", exact=True).click()
    page.get_by_text("Search crop", exact=True).click()
    page.get_by_text("Image search complete.", exact=False).wait_for()
    print("Image", cards.first.inner_text())
    desc.fill("person wearing a red jacket")
    page.get_by_text("Search image and text", exact=True).click()
    page.get_by_text("Combined score", exact=False).first.wait_for()
    print("Combined", cards.first.inner_text())
    expect(cards.first.locator("img")).to_be_visible()
    page.set_viewport_size(dict(width=390, height=850))
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        check(browser.new_page())
        browser.close()
