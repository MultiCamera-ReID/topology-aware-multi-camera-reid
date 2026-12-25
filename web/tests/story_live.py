"""Live validation gallery, detection pages and run-scoped lock."""

import os

from playwright.sync_api import expect, sync_playwright


def check(page):
    root = os.getenv("SCOUT_WEB_URL", "http://127.0.0.1:5173").rstrip("/")
    runs = page.request.get(root + "/v1/runs?limit=100").json()
    run = next(r["id"] for r in runs if r["payload"]["mode"] == "saved")
    other = next(r["id"] for r in runs if r["id"] != run and r["status"] == "completed")
    page.set_default_timeout(15000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(root + "/search?run=" + run)
    field = page.get_by_label("Person number")
    field.fill("237")
    field.press("Enter")
    card = page.locator(".pv-card")
    expect(card).to_have_count(1, timeout=30000)
    card.click()
    dialog = page.get_by_role("dialog", name="Person evidence")
    expect(dialog.locator(".visits section")).to_have_count(4)
    expect(dialog.locator(".storySummary")).to_contain_text("4 cameras")
    dialog.get_by_text("Lock person", exact=True).click()
    dialog.get_by_text("Timeline", exact=True).click()
    expect(dialog.locator(".visitStrip button")).to_have_count(4)
    dialog.get_by_text("All detections", exact=True).click()
    rows = dialog.locator(".detectionRow")
    expect(rows).to_have_count(16)
    first = rows.first.inner_text()
    dialog.get_by_text("Next detections").click()
    expect(rows.first).not_to_have_text(first)
    rows.first.focus()
    frame = rows.first.locator("strong").inner_text().split("Frame ")[1]
    expect(dialog.locator(".storyPreview strong")).to_contain_text("Frame " + frame)
    expect(dialog.locator(".storyBox")).to_be_visible()
    dialog.get_by_text("Play sampled clip").click()
    expect(dialog.get_by_text("Stop clip")).to_be_visible()
    dialog.get_by_text("Stop clip").click()
    dialog.get_by_text("Open camera").click()
    expect(page.locator(".box.pinned")).to_have_count(1)
    page.go_back()
    expect(dialog).to_be_visible()
    page.go_back()
    expect(dialog).to_be_hidden()
    expect(field).to_have_value("237")
    expect(card).to_contain_text("Locked")
    page.goto(root + "/?run=" + run + "&layout=4&frame=8400")
    expect(page.locator(".box.pinned")).to_have_count(2)
    page.get_by_text("Person map", exact=True).click()
    expect(page.locator(".visitMap .visited")).to_have_count(4)
    expect(page.locator(".cameraDiagram a")).to_have_count(4)
    journey = page.locator(".personMap")
    expect(journey.locator(".journeyClip img")).to_be_visible()
    expect(journey.locator(".cameraVisits img").first).to_be_visible()
    journey.locator(".journeyEdges button").nth(1).focus()
    expect(journey.locator(".journeyEvidence")).to_contain_text(
        "Missing coverage 12.904 s"
    )
    expect(journey.locator(".journeyEvidence")).to_contain_text(
        "Association confidence unavailable"
    )
    journey.get_by_text("Play journey", exact=True).click()
    expect(journey.locator("aside h3")).to_contain_text("Visit 2 of 4", timeout=15000)
    journey.get_by_text("Pause journey", exact=True).click()
    expect(journey.locator(".visitStrip [aria-current=true]")).to_contain_text(
        "2 · Cam 1"
    )
    expect(journey.locator(".journeyClip img")).to_be_visible()
    page.get_by_role("button", name="Unlock", exact=True).click()
    expect(page.locator(".lockBar")).to_have_count(0)
    page.goto(root + "/?run=" + run + "&layout=4&frame=8400")
    page.get_by_label("Inspect Person 237 in Camera 01", exact=True).click()
    dialog.get_by_text("Lock person", exact=True).click()
    dialog.get_by_text("Back to cameras").click()
    expect(page.locator(".box.pinned")).to_have_count(2)
    page.goto(root + "/search?run=" + other)
    page.get_by_label("Person number").wait_for()
    page.wait_for_function("!sessionStorage.getItem('scout.personLock')")
    assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        check(browser.new_page())
        browser.close()
