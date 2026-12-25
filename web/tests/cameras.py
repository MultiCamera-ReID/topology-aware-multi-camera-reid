"""Optional browser rehearsal against the local eight-camera validation stack."""

import os

from playwright.sync_api import sync_playwright


def check(page):
    url = os.getenv("SCOUT_WEB_URL", "http://127.0.0.1:5173/")
    page.goto(url)

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def frames(count):
        page.wait_for_function(
            """n => document.images.length === n &&
            Array.from(document.images).every(i => i.naturalWidth > 0)""",
            arg=count,
        )

    for size in (1, 2, 4, 8):
        click(f"{size} camera layout")
        frames(size)
    click("Expand Camera 03")
    page.get_by_role("dialog").wait_for()
    page.keyboard.press("Escape")
    click("Next sample")
    page.get_by_text("Frame 8401").wait_for()
    page.reload()
    frames(8)
    page.get_by_text("Frame 8401").wait_for()
    page.set_viewport_size(dict(width=390, height=844))
    click("2 camera layout")
    frames(2)
    click("Next cameras")
    page.get_by_text("Camera 02", exact=True).wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.set_viewport_size(dict(width=1440, height=970))
    assert not page.locator('a[href^="/review"],a[href^="/rehearsal"]').count()
    assert "SCOUT comparison" not in page.get_by_label("Recording session").inner_text()
    for label, target in [
        ("Camera Map", "Calibrated connectivity"),
        ("Person Search", "Find a person"),
    ]:
        page.get_by_text(label, exact=True).click()
        page.get_by_text(target, exact=True).first.wait_for()
        assert not page.locator('a[href^="/review"],a[href^="/rehearsal"]').count()
        page.goto(url)
    pattern = "**/v1/runs?*"
    page.route(pattern, lambda route: route.fulfill(json=[]))
    page.reload()
    page.get_by_text("Add your camera footage").wait_for()
    page.unroute(pattern)
    page.route(pattern, lambda route: route.abort())
    page.reload()
    page.get_by_text("Cannot reach the camera service").wait_for()
    page.unroute(pattern)
    click("Retry")
    frames(4)


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        check(browser.new_page())
        browser.close()
        print("Camera review passed")
