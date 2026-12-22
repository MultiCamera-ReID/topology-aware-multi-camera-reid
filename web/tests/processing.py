"""Exercise the full queue on an isolated stack with two local person clips."""

import os
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


def main():
    base = os.environ["SCOUT_TEST_WEB_URL"].rstrip("/")
    files = [Path(os.environ[f"SCOUT_TEST_VIDEO_{i}"]) for i in (0, 1)]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page()
        page.on("dialog", lambda dialog: dialog.accept())
        page.goto(base + "/sessions")
        page.get_by_label("Session name").fill("Queue test " + str(uuid4()))
        page.locator("input[type=file]").set_input_files(files)
        page.get_by_text("Upload 2 recordings").click()
        page.get_by_text("Start processing").click()
        page.wait_for_url("**/?run=*")
        panel = page.locator(".processing")
        expect(panel).to_contain_text("Camera media ready", timeout=15000)
        page.get_by_text("Cancel processing").click()
        expect(panel).to_contain_text("Cancelled")
        page.get_by_text("Retry processing").click()
        expect(panel).to_contain_text("Search ready", timeout=300000)
        expect(page.locator(".playback video")).to_have_count(2)
        page.get_by_label("Session timeline").fill("300000")
        expect(page.locator(".caption").first).to_contain_text("Frame 3")
        page.locator(".box").first.wait_for()
        page.get_by_text("Hide boxes", exact=True).click()
        expect(page.locator(".box")).to_have_count(0)
        page.get_by_text("Show boxes", exact=True).click()
        page.locator(".box").first.evaluate("el=>el.click()")
        expect(page.get_by_role("dialog", name="Person evidence")).to_be_visible()
        page.keyboard.press("Escape")
        page.reload()
        expect(panel).to_contain_text("Graph ready (uncalibrated)")
        page.locator(".processing a").click()
        expect(page.get_by_text("Query track", exact=True)).to_be_visible(timeout=30000)
        expect(page.get_by_text("Cross-camera gallery", exact=True)).to_be_visible(
            timeout=30000
        )
        print("Search results opened after cancel, retry and reload")
        browser.close()


if __name__ == "__main__":
    main()
