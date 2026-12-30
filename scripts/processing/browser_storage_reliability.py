"""Regression test for EDIT-041 browser storage reliability (R11a).

Tests full denial (throwing getters), single-store denial, write/remove
failures, and malformed storage values across sidebar, Search, Camera map,
History/Person lock, and site-switch cancellation/confirmation.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid

from playwright.sync_api import expect, sync_playwright


BLOCK_BOTH_SCRIPT = """(() => {
  const err = () => new DOMException("The operation is insecure.", "SecurityError");
  Object.defineProperty(window, "localStorage", { configurable: true, get() { throw err(); } });
  Object.defineProperty(window, "sessionStorage", { configurable: true, get() { throw err(); } });
})();"""

BLOCK_LOCAL_SCRIPT = """(() => {
  const err = () => new DOMException("The operation is insecure.", "SecurityError");
  Object.defineProperty(window, "localStorage", { configurable: true, get() { throw err(); } });
})();"""

BLOCK_SESSION_SCRIPT = """(() => {
  const err = () => new DOMException("The operation is insecure.", "SecurityError");
  Object.defineProperty(window, "sessionStorage", { configurable: true, get() { throw err(); } });
})();"""

FAIL_WRITES_SCRIPT = """(() => {
  const quota = () => new DOMException("QuotaExceededError", "QuotaExceededError");
  for (const proto of [Storage.prototype]) {
    proto.setItem = function () { throw quota(); };
    proto.removeItem = function () { throw quota(); };
  }
})();"""


def tab(page, name: str) -> None:
    nav = page.get_by_role("navigation", name="Main navigation")
    menu = page.get_by_role("button", name="Navigation menu")
    expect(nav.or_(menu).first).to_be_visible(timeout=15000)
    if menu.is_visible() and menu.get_attribute("aria-expanded") != "true":
        menu.click()
    nav.get_by_role("link", name=name, exact=True).click()


def wait_for_app_ready(page) -> None:
    expect(page.locator(".arc")).to_be_visible(timeout=15000)
    expect(page.get_by_role("button", name="Collapse sidebar").or_(page.get_by_role("button", name="Expand sidebar")).first).to_be_visible(timeout=15000)


def check_persistence_notice(page, should_exist: bool) -> None:
    notice = page.get_by_text("Browser storage is unavailable", exact=False)
    if should_exist:
        expect(notice.first).to_be_visible(timeout=10000)
        assert notice.count() == 1, f"Expected 1 storage warning, saw {notice.count()}"
    else:
        expect(notice).to_have_count(0)


def check_core_workflows(page, expect_warning: bool) -> None:
    page.on("pageerror", lambda exc: page.evaluate("m => { window.__pageErrors = (window.__pageErrors || []).concat(m); }", str(exc)))
    wait_for_app_ready(page)
    check_persistence_notice(page, expect_warning)

    # Sidebar toggle preserves state within session across tabs
    collapse_btn = page.get_by_role("button", name="Collapse sidebar")
    collapse_btn.click()
    expect(page.locator(".arc")).to_have_attribute("data-sidebar-collapsed", "true")
    expect(page.get_by_role("button", name="Expand sidebar")).to_be_visible()

    # Search draft persists across tab switch and Back navigation
    tab(page, "Search")
    prompt = page.get_by_role("textbox", name="What are you looking for?")
    prompt.fill("R11a restricted storage draft")
    page.get_by_role("button", name="Set date and time", exact=True).click()
    page.get_by_label("Start", exact=True).fill("2026-12-25T12:45:00")
    page.get_by_label("End", exact=True).fill("2026-12-25T12:47:00")
    tab(page, "Coverage")
    tab(page, "Search")
    expect(prompt).to_have_value("R11a restricted storage draft")
    expect(page.locator(".arc")).to_have_attribute("data-sidebar-collapsed", "true")

    # Camera map unsaved edit & Undo survive tab switches without crashing
    tab(page, "Camera map")
    expect(page.get_by_role("heading", name="Camera map", exact=True)).to_be_visible(timeout=15000)
    auto_arrange = page.get_by_role("button", name="Auto-arrange", exact=True)
    expect(auto_arrange).to_be_visible(timeout=15000)
    auto_arrange.click()
    page.get_by_role("button", name="Apply layout", exact=True).click()
    undo_btn = page.get_by_role("button", name="Undo", exact=True)
    expect(undo_btn).to_be_enabled()
    tab(page, "Storage")
    tab(page, "Camera map")
    expect(undo_btn).to_be_enabled()
    undo_btn.click()

    # History -> open saved search -> lock person (or review existing lock) -> return
    tab(page, "History")
    saved_link = page.locator('a[href*="&request="]:visible').first
    expect(saved_link).to_be_visible(timeout=15000)
    saved_link.click()
    lock_btn = page.get_by_role("button", name="Lock person").first
    resume_btn = page.get_by_role("button", name="Resume locked review").first
    if lock_btn.or_(resume_btn).first.is_visible(timeout=10000):
        if lock_btn.is_visible():
            lock_btn.click()
            expect(page.get_by_text("Locked person", exact=False).filter(visible=True).first).to_be_visible(timeout=10000)
        else:
            resume_btn.click()
        tab(page, "Cameras")
        tab(page, "Search")
        tab(page, "History")
        saved_link.click()
        expect(page.get_by_role("button", name="Return to results").or_(page.get_by_role("button", name="Resume locked review")).first).to_be_visible(timeout=10000)

    errors = page.evaluate("() => window.__pageErrors || []")
    assert not errors, f"Uncaught page errors during storage-restricted run: {errors}"


def check_site_switch_isolation(browser, base_url: str, site: str) -> None:
    second_site = str(uuid.uuid4())
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    context.add_init_script(BLOCK_BOTH_SCRIPT)
    page = context.new_page()

    def mock_sites(route):
        if route.request.url.rstrip("/").endswith("/v2/sites"):
            resp = route.fetch()
            items = resp.json()
            if isinstance(items, list) and items:
                clone = dict(items[0], id=second_site, name="R11a Disposable Second Site")
                items = [items[0], clone]
            route.fulfill(response=resp, json=items)
        else:
            route.continue_()

    page.route("**/v2/sites", mock_sites)
    page.goto(f"{base_url.rstrip('/')}/?site={site}")
    wait_for_app_ready(page)
    tab(page, "Search")
    prompt = page.get_by_role("textbox", name="What are you looking for?")
    prompt.fill("R11a cross-site draft")

    # Cancel site switch -> draft must remain
    page.once("dialog", lambda d: d.dismiss())
    page.get_by_role("button", name="Active site:", exact=False).click()
    page.get_by_role("option", name="R11a Disposable Second Site").click()
    expect(prompt).to_have_value("R11a cross-site draft")

    # Confirm site switch -> triggers navigation and clears temporary fallback state
    page.once("dialog", lambda d: d.accept())
    page.get_by_role("button", name="Active site:", exact=False).click()
    page.get_by_role("option", name="R11a Disposable Second Site").click()
    page.wait_for_url(f"**?site={second_site}*", timeout=10000)
    expect(page.get_by_role("textbox", name="What are you looking for?")).to_have_value("")
    context.close()


def check_malformed_values(browser, base_url: str, site: str) -> None:
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    context.add_init_script(
        f"""(() => {{
          const site = {json.dumps(site)};
          localStorage.setItem("archive.sidebar.collapsed", "corrupt");
          localStorage.setItem("personreid-map-draft:" + site, "{{broken-json");
          sessionStorage.setItem("personreid-map-draft:" + site, "{{broken-json");
          sessionStorage.setItem("personreid-locked:" + site + ":badreq", "{{broken-json");
        }})();"""
    )
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(f"{base_url.rstrip('/')}/?site={site}")
    wait_for_app_ready(page)
    expect(page.locator(".arc")).to_have_attribute("data-sidebar-collapsed", "false")
    tab(page, "Camera map")
    expect(page.get_by_role("heading", name="Camera map", exact=True)).to_be_visible(timeout=15000)
    expect(page.get_by_text("The local draft could not be loaded.", exact=True)).to_be_visible(timeout=10000)
    assert not errors, f"Malformed storage triggered uncaught error: {errors}"
    context.close()


def check_ui_lock_recovery(browser, base_url: str, site: str) -> None:
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    context.add_init_script("""(() => {
      const origRemove = Storage.prototype.removeItem;
      const origSessionDesc = Object.getOwnPropertyDescriptor(Window.prototype, "sessionStorage")
        || Object.getOwnPropertyDescriptor(window, "sessionStorage");
      window.__r11aMode = "normal";
      window.__setR11aMode = (mode) => { window.__r11aMode = mode; };
      Storage.prototype.removeItem = function (key) {
        if (window.__r11aMode === "fail_remove") {
          throw new DOMException("Simulated removeItem failure", "SecurityError");
        }
        return origRemove.call(this, key);
      };
      if (origSessionDesc?.get) {
        Object.defineProperty(window, "sessionStorage", {
          configurable: true,
          get() {
            if (window.__r11aMode === "blocked") {
              throw new DOMException("Simulated storage outage", "SecurityError");
            }
            return origSessionDesc.get.call(this);
          },
        });
      }
    })();""")
    page = context.new_page()
    page.goto(f"{base_url.rstrip('/')}/?site={site}")
    wait_for_app_ready(page)

    tab(page, "History")
    saved_link = page.locator('a[href*="&request="]:visible').first
    expect(saved_link).to_be_visible(timeout=15000)
    saved_link.click()

    lock_btn = page.get_by_role("button", name="Lock person").first
    resume_btn = page.get_by_role("button", name="Resume locked review").first
    expect(lock_btn.or_(resume_btn).first).to_be_visible(timeout=15000)
    if lock_btn.is_visible():
        lock_btn.click()
    else:
        resume_btn.click()

    ref_opts = page.get_by_text("Reference options", exact=True).first
    expect(ref_opts).to_be_visible(timeout=10000)
    ref_opts.click()
    unlock_btn = page.get_by_role("button", name="Unlock person", exact=True).first
    expect(unlock_btn).to_be_visible(timeout=10000)

    # Simulate removeItem failure while unlocking
    page.evaluate("() => window.__setR11aMode('fail_remove')")
    unlock_btn.click()
    expect(page.get_by_role("button", name="Lock person").first).to_be_visible(timeout=10000)

    # Simulate storage outage, recover storage, and verify old lock does NOT reappear on navigation
    page.evaluate("() => window.__setR11aMode('blocked')")
    tab(page, "Coverage")
    page.evaluate("() => window.__setR11aMode('normal')")
    tab(page, "History")
    saved_link.click()
    expect(page.get_by_role("button", name="Resume locked review")).to_have_count(0)
    # Creating a new lock afterward works cleanly
    page.get_by_role("button", name="Lock person").first.click()
    expect(page.get_by_role("heading", name="Person journey").filter(visible=True).first).to_be_visible(timeout=10000)
    expect(page.get_by_role("heading", name="Locked sighting").filter(visible=True).first).to_be_visible(timeout=10000)
    context.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:5177")
    parser.add_argument("--site", default="1c239d67-8175-4d63-a8c0-9b4db5de2f4a")
    args = parser.parse_args()

    scenarios = [
        ("both_blocked", BLOCK_BOTH_SCRIPT, True),
        ("local_blocked", BLOCK_LOCAL_SCRIPT, True),
        ("session_blocked", BLOCK_SESSION_SCRIPT, True),
        ("write_failed", FAIL_WRITES_SCRIPT, True),
    ]

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        try:
            for name, script, warn in scenarios:
                print(f"Running storage scenario: {name}")
                context = browser.new_context(viewport={"width": 1440, "height": 900})
                context.add_init_script(script)
                page = context.new_page()
                # Also test root URL without ?site= so default site lookup runs under blocked storage.
                page.goto(f"{args.url.rstrip('/')}/")
                expect(page.locator(".arc")).to_be_visible(timeout=15000)
                page.goto(f"{args.url.rstrip('/')}/?site={args.site}")
                check_core_workflows(page, warn)
                context.close()
                print(f"  PASS: {name}")

            print("Running storage scenario: site_switch_isolation")
            check_site_switch_isolation(browser, args.url, args.site)
            print("  PASS: site_switch_isolation")

            print("Running storage scenario: malformed_values")
            check_malformed_values(browser, args.url, args.site)
            print("  PASS: malformed_values")

            print("Running storage scenario: ui_lock_recovery")
            check_ui_lock_recovery(browser, args.url, args.site)
            print("  PASS: ui_lock_recovery")
        finally:
            browser.close()
    print("ALL R11A STORAGE BROWSER CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
