"""Browser regression test for EDIT-042 site access, classification, and responsive R11a UI checks."""

from __future__ import annotations

import argparse

from playwright.sync_api import expect, sync_playwright


def check_restricted_and_picker(browser, url: str, std_site: str, demo_site: str, qa_site: str) -> None:
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()

    # 1. Authorized site opens; operator mode hides all demo/QA sites from picker.
    page.goto(f"{url}/?site={std_site}")
    trigger = page.get_by_role("button", name="Active site:", exact=False)
    expect(trigger).to_be_visible(timeout=15000)
    trigger.click()
    find_input = page.get_by_role("combobox", name="Find site")
    expect(find_input).to_be_visible()

    for query in ("Demo", "QA", "r8b", "M5", "R4"):
        find_input.fill(query)
        expect(page.get_by_text("No sites found", exact=True)).to_be_visible()

    # Searching for existing second standard site finds only that site; typing does not switch.
    find_input.fill("Secondary")
    expect(page.get_by_role("option", name="R11a Secondary Standard")).to_be_visible()
    assert std_site in page.url, "Typing in Find site unexpectedly navigated"
    find_input.fill("")
    find_input.press("Escape")
    expect(find_input).to_have_count(0)

    # 2. Direct deep links to restricted demo/QA sites show block message, zero fallback data.
    for blocked, path in (
        (demo_site, f"/?site={demo_site}"),
        (qa_site, f"/investigate?site={qa_site}&request=11111111-1111-1111-1111-111111111111"),
    ):
        page.goto(f"{url}{path}")
        expect(page.get_by_role("heading", name="Site unavailable or restricted")).to_be_visible(timeout=10000)
        expect(page.get_by_role("heading", name="Choose an authorized site")).to_be_visible()
        expect(page.locator(".arc")).to_have_count(0)
        for api_path in (
            f"/v2/sites/{blocked}",
            f"/v2/sites/{blocked}/archive",
            f"/v2/sites/{blocked}/topology",
            f"/v2/sites/{blocked}/cache",
        ):
            status = page.evaluate(
                "async p => (await fetch(p)).status",
                api_path,
            )
            assert status == 403, f"Expected 403 for {api_path}, got {status}"

    # Clicking an authorized site recovers into standard workspace
    page.get_by_role("link", name="SCOUT Sequence 1 - Eight Camera Playback").click()
    expect(page.locator(".arc")).to_be_visible(timeout=15000)
    context.close()


def check_responsive_and_touch(browser, url: str, std_site: str) -> None:
    # Short desktop viewport (1440x360): every destination reachable & sidebar toggle visible without page overflow
    short_ctx = browser.new_context(viewport={"width": 1440, "height": 360})
    short_pg = short_ctx.new_page()
    short_pg.goto(f"{url}/?site={std_site}")
    expect(short_pg.get_by_role("button", name="Collapse sidebar")).to_be_visible(timeout=15000)
    for dest in ("Cameras", "Coverage", "Search", "History", "Camera map", "Setup", "Storage"):
        link = short_pg.get_by_role("navigation", name="Main navigation").get_by_role("link", name=dest, exact=True)
        link.scroll_into_view_if_needed()
        expect(link).to_be_visible()
    overflow = short_pg.evaluate("document.documentElement.scrollWidth > window.innerWidth")
    assert not overflow, "Horizontal overflow on 1440x360"
    short_ctx.close()

    # Mobile touch (390x844, has_touch=True): Menu drawer & keyboard Escape focus restore
    mobile_ctx = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
    mobile_pg = mobile_ctx.new_page()
    mobile_pg.goto(f"{url}/?site={std_site}")
    menu = mobile_pg.get_by_role("button", name="Navigation menu")
    expect(menu).to_be_visible(timeout=15000)
    menu.tap()
    expect(menu).to_have_attribute("aria-expanded", "true")
    mobile_pg.keyboard.press("Escape")
    expect(menu).to_have_attribute("aria-expanded", "false")
    expect(menu).to_be_focused()
    mobile_ctx.close()


def check_keyboard_zoom_and_unsaved_journey(browser, url: str, std_site: str) -> None:
    # 200% zoom viewport simulation (720x450 = 1440x900 / 2 -> drawer active <= 960px)
    zoom_ctx = browser.new_context(viewport={"width": 720, "height": 450})
    zoom_pg = zoom_ctx.new_page()
    zoom_pg.goto(f"{url}/?site={std_site}")
    expect(zoom_pg.locator(".arc")).to_be_visible(timeout=15000)

    menu_btn = zoom_pg.get_by_role("button", name="Navigation menu")
    expect(menu_btn).to_be_visible()
    nav = zoom_pg.get_by_role("navigation", name="Main navigation")
    for dest in ("Coverage", "Search", "History", "Camera map", "Setup", "Storage", "Cameras"):
        menu_btn.focus()
        menu_btn.press("Enter")
        expect(menu_btn).to_have_attribute("aria-expanded", "true")
        link = nav.get_by_role("link", name=dest, exact=True)
        link.focus()
        link.press("Enter")
        expect(zoom_pg.locator(".arcMobileDest")).to_have_text(dest)
        expect(menu_btn).to_have_attribute("aria-expanded", "false")
        assert not zoom_pg.evaluate("document.documentElement.scrollWidth > window.innerWidth"), f"Horizontal overflow on {dest} at 720x450"

    # Switch to 1440x900 desktop: keyboard Collapse/Expand sidebar + Lock person + unsaved decision cancel
    zoom_pg.set_viewport_size({"width": 1440, "height": 900})
    toggle = zoom_pg.get_by_role("button", name="Collapse sidebar")
    expect(toggle).to_be_visible()
    toggle.focus()
    toggle.press("Enter")
    expand = zoom_pg.get_by_role("button", name="Expand sidebar")
    expect(expand).to_be_focused()
    assert not zoom_pg.evaluate("document.documentElement.scrollWidth > window.innerWidth"), "Overflow in collapsed desktop"
    expand.press("Enter")
    expect(zoom_pg.get_by_role("button", name="Collapse sidebar")).to_be_focused()

    nav.get_by_role("link", name="History", exact=True).click()
    saved_link = zoom_pg.locator('a[href*="&request="]:visible').first
    expect(saved_link).to_be_visible(timeout=15000)
    saved_link.click()
    lock_btn = zoom_pg.get_by_role("button", name="Lock person").first
    resume_btn = zoom_pg.get_by_role("button", name="Resume locked review").first
    if lock_btn.or_(resume_btn).first.is_visible(timeout=10000):
        if lock_btn.is_visible():
            lock_btn.click()
        else:
            resume_btn.click()
        accept_btn = zoom_pg.get_by_role("button", name="Accept", exact=True).first
        expect(accept_btn).to_be_visible(timeout=10000)
        accept_btn.click()
        # Cancel switching to second standard site -> decision stays intact
        zoom_pg.once("dialog", lambda d: d.dismiss())
        zoom_pg.get_by_role("button", name="Active site:", exact=False).click()
        zoom_pg.get_by_role("option", name="R11a Secondary Standard").click()
        expect(accept_btn).to_have_attribute("aria-pressed", "true")
    zoom_ctx.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:5178")
    parser.add_argument("--site", default="1c239d67-8175-4d63-a8c0-9b4db5de2f4a")
    parser.add_argument("--demo-site", default="aa7f747d-4115-408a-a70c-56ec5ebe58b6")
    parser.add_argument("--qa-site", default="7967c01f-c28e-4b84-9527-26b39b8cfe0a")
    args = parser.parse_args()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        try:
            check_restricted_and_picker(browser, args.url.rstrip("/"), args.site, args.demo_site, args.qa_site)
            print("PASS: restricted_and_picker")
            check_responsive_and_touch(browser, args.url.rstrip("/"), args.site)
            print("PASS: responsive_and_touch")
            check_keyboard_zoom_and_unsaved_journey(browser, args.url.rstrip("/"), args.site)
            print("PASS: keyboard_zoom_and_unsaved_journey")
        finally:
            browser.close()
    print("ALL R11A SITE ACCESS BROWSER CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
