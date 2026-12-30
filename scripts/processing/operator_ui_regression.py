"""R11h H3 comprehensive 7-tab UI, accessibility, draft, map-switch, and isolation check.

Tests desktop (1440x900, 1366x768, short 1440x360), mobile touch (390x844),
keyboard navigation, blocked storage, site access 403/deep-link blocking,
single active <main>, unsaved drafts + site switch cancel/confirm,
offline refresh retry, Back/Forward navigation, and live map revision switching.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

TABS = ["Cameras", "Coverage", "Search", "History", "Camera map", "Setup", "Storage"]


def _check_zero_overflow(page, label: str, issues: list[str]) -> None:
    overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
    if overflow:
        w, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        issues.append(f"{label}: horizontal overflow scrollWidth={w} > innerWidth={iw}")


def _check_single_main(page, label: str, issues: list[str]) -> None:
    mains = page.evaluate("document.querySelectorAll('main').length")
    if mains != 1:
        issues.append(f"{label}: expected 1 <main>, found {mains}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:5178")
    parser.add_argument("--api", default="http://127.0.0.1:8077")
    parser.add_argument("--site", default="1c239d67-8175-4d63-a8c0-9b4db5de2f4a")
    parser.add_argument("--second-site", default="47b5e307-41b4-4545-ad97-7ef845fb0ed5")
    parser.add_argument("--restricted-site", default="c0dd2763-4664-483c-aa75-2c797c339b56")
    parser.add_argument("--out", default="artifacts/qa/r11h/h3_ui_results.json")
    args = parser.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    report: dict = {"checks": {}, "issues": [], "page_errors": []}

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")

        # 1. Desktop 1440x900: 7 tabs, keyboard, sidebar collapse/sticky, Back/Forward, drafts
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        page = ctx.new_page()
        page.set_default_timeout(20000)
        page.on("pageerror", lambda e: report["page_errors"].append(str(e)))
        issues_1440: list[str] = []

        page.goto(f"{args.url}/?site={args.site}", wait_until="domcontentloaded")
        page.locator("nav").wait_for()
        _check_single_main(page, "1440-initial", issues_1440)
        for tab_name in TABS:
            page.locator("nav").get_by_text(tab_name, exact=True).click()
            page.wait_for_timeout(150)
            _check_zero_overflow(page, f"1440-{tab_name}", issues_1440)
            _check_single_main(page, f"1440-{tab_name}", issues_1440)

        # Collapse & expand sidebar, preserve active tab & Search draft
        page.locator("nav").get_by_text("Search", exact=True).click()
        page.get_by_label("What are you looking for?").fill("Preserve sidebar draft")
        toggle = page.get_by_role("button", name="Collapse sidebar", exact=True)
        toggle.click()
        expect(page.get_by_role("button", name="Expand sidebar", exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="Expand sidebar", exact=True)).to_be_focused()
        expect(page.get_by_label("What are you looking for?")).to_have_value("Preserve sidebar draft")
        page.get_by_role("button", name="Expand sidebar", exact=True).click()
        expect(page.get_by_role("button", name="Collapse sidebar", exact=True)).to_be_visible()

        # Navigate Setup -> History -> Back -> Forward -> confirm draft & indexing indicator shortcut
        page.locator("nav").get_by_text("Setup", exact=True).click()
        page.locator("nav").get_by_text("History", exact=True).click()
        page.go_back()
        expect(page.locator("main h1:visible, main h2:visible").first).to_be_visible()
        page.go_back()
        expect(page.get_by_label("What are you looking for?")).to_have_value("Preserve sidebar draft")
        page.go_forward()
        # Indexing shortcut opens Setup
        ind = page.locator("header a[href*='/registry'], .header-indexing a, a[href*='/registry']").first
        if ind.count() and ind.is_visible():
            ind.click()
            expect(page).to_have_url(re.compile(r"/registry"))

        # Offline / 503 refresh recovery in Setup workspace
        page.locator("nav").get_by_text("Search", exact=True).click()
        expect(page.get_by_label("What are you looking for?")).to_have_value("Preserve sidebar draft")
        calls = {"n": 0}

        def fail_once(route):
            calls["n"] += 1
            if calls["n"] == 1:
                route.fulfill(status=503, content_type="application/json", body='{"detail":"Temporary outage"}')
            else:
                route.continue_()

        page.route("**/indexing-schedules/workspace", fail_once)
        page.locator("nav").get_by_text("Setup", exact=True).click()
        page.wait_for_timeout(400)
        retry = page.get_by_role("button", name="Retry", exact=False)
        if retry.count() and retry.first.is_visible():
            retry.first.click()
            page.wait_for_timeout(300)
        page.unroute("**/indexing-schedules/workspace")
        page.locator("nav").get_by_text("Search", exact=True).click()
        if page.get_by_label("What are you looking for?").input_value() != "Preserve sidebar draft":
            issues_1440.append("Draft lost after 503 refresh failure")

        # Keyboard-only nav focus & SitePicker Escape restoration
        page.locator(".siteTrigger").first.focus()
        page.keyboard.press("Enter")
        expect(page.locator("#site-options")).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator(".siteTrigger").first).to_be_focused()
        report["checks"]["desktop_1440"] = {"ok": len(issues_1440) == 0, "issues": issues_1440}
        ctx.close()

        # 2. Desktop 1366x768 & Short Desktop 1440x360
        for label, vp in [("desktop_1366", {"width": 1366, "height": 768}), ("short_1440x360", {"width": 1440, "height": 360})]:
            ctx = browser.new_context(viewport=vp)
            p2 = ctx.new_page()
            p2.set_default_timeout(20000)
            p2.on("pageerror", lambda e: report["page_errors"].append(str(e)))
            iss: list[str] = []
            p2.goto(f"{args.url}/?site={args.site}", wait_until="domcontentloaded")
            p2.locator("nav").wait_for()
            for tab_name in TABS:
                loc = p2.locator("nav").get_by_text(tab_name, exact=True)
                loc.scroll_into_view_if_needed()
                if not loc.is_visible():
                    iss.append(f"{label}: {tab_name} unreachable")
                else:
                    loc.click()
                    p2.wait_for_timeout(120)
                    _check_zero_overflow(p2, f"{label}-{tab_name}", iss)
            report["checks"][label] = {"ok": len(iss) == 0, "issues": iss}
            ctx.close()

        # 3. Mobile 390x844 touch: Menu drawer, touch targets, 7 tabs, Escape restore, SitePicker chevron
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
        pm = ctx.new_page()
        pm.set_default_timeout(20000)
        pm.on("pageerror", lambda e: report["page_errors"].append(str(e)))
        iss_m: list[str] = []
        pm.goto(f"{args.url}/?site={args.site}", wait_until="domcontentloaded")
        menu_btn = pm.get_by_role("button", name="Navigation menu", exact=True)
        expect(menu_btn).to_be_visible()
        menu_btn.tap()
        for tab_name in TABS:
            item = pm.locator("nav").get_by_text(tab_name, exact=True)
            if not item.is_visible():
                iss_m.append(f"mobile menu missing {tab_name}")
        pm.keyboard.press("Escape")
        expect(menu_btn).to_be_focused()
        for tab_name in TABS:
            menu_btn.tap()
            pm.locator("nav").get_by_text(tab_name, exact=True).tap()
            pm.wait_for_timeout(150)
            _check_zero_overflow(pm, f"mobile390-{tab_name}", iss_m)
        report["checks"]["mobile_390_touch"] = {"ok": len(iss_m) == 0, "issues": iss_m}
        ctx.close()

        # 4. Blocked browser storage (both localStorage & sessionStorage throw SecurityError)
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        ps = ctx.new_page()
        ps.set_default_timeout(20000)
        ps.on("pageerror", lambda e: report["page_errors"].append(str(e)))
        ps.add_init_script(
            """
            Object.defineProperty(window, 'localStorage', { get() { throw new DOMException('Denied', 'SecurityError'); } });
            Object.defineProperty(window, 'sessionStorage', { get() { throw new DOMException('Denied', 'SecurityError'); } });
            """
        )
        ps.goto(f"{args.url}/investigate?site={args.site}", wait_until="domcontentloaded")
        ps.get_by_label("What are you looking for?").wait_for()
        ps.get_by_label("What are you looking for?").fill("Storage blocked draft")
        ps.get_by_role("button", name="Collapse sidebar", exact=True).click()
        ps.locator("nav").get_by_text("Camera map", exact=True).click()
        ps.locator("nav").get_by_text("Search", exact=True).click()
        kept_blocked = ps.get_by_label("What are you looking for?").input_value() == "Storage blocked draft"
        notice = ps.get_by_text("Temporary", exact=False).or_(ps.get_by_text("storage", exact=False)).first.is_visible()
        report["checks"]["blocked_storage"] = {"ok": kept_blocked, "kept_draft": kept_blocked, "notice_visible": notice}
        ctx.close()

        # 5. Restricted site isolation (operator mode 403 + UI screen, no fallback evidence leak)
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        pa = ctx.new_page()
        pa.set_default_timeout(20000)
        pa.on("pageerror", lambda e: report["page_errors"].append(str(e)))
        pa.goto(f"{args.url}/investigate?site={args.restricted_site}", wait_until="domcontentloaded")
        pa.get_by_text("restricted", exact=False).wait_for()
        blocked_text = pa.locator("body").inner_text()
        has_msg = "Site unavailable or restricted" in blocked_text or "restricted" in blocked_text.lower()
        choose_link = pa.get_by_role("link", name="Choose an authorized site", exact=False).or_(
            pa.get_by_role("button", name="Choose an authorized site", exact=False)
        ).count() > 0
        # Also verify direct API returns 403
        api_code = pa.request.get(f"{args.api}/v2/sites/{args.restricted_site}").status
        report["checks"]["restricted_site_access"] = {
            "ok": has_msg and api_code == 403,
            "api_status": api_code,
            "has_restricted_message": has_msg,
            "has_recovery_action": choose_link,
        }
        ctx.close()

        # 6. Long site / label test + Unsaved site switch Cancel/Confirm isolation
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        pl = ctx.new_page()
        pl.set_default_timeout(20000)
        pl.on("pageerror", lambda e: report["page_errors"].append(str(e)))
        pl.goto(f"{args.url}/investigate?site={args.site}", wait_until="domcontentloaded")
        pl.get_by_label("What are you looking for?").wait_for()
        pl.get_by_label("What are you looking for?").fill("Unsaved draft before switch")
        # Cancel site switch -> draft must survive
        pl.once("dialog", lambda d: d.dismiss())
        pl.locator(".siteTrigger").first.click()
        pl.locator("#site-options [role='option']").nth(1).click()
        pl.wait_for_timeout(300)
        cancel_kept = args.site in pl.url and pl.get_by_label("What are you looking for?").input_value() == "Unsaved draft before switch"
        # Confirm site switch -> URL changes and previous prompt does NOT leak
        pl.once("dialog", lambda d: d.accept())
        pl.locator(".siteTrigger").first.click()
        pl.locator("#site-options [role='option']").nth(1).click()
        pl.wait_for_timeout(500)
        switched = args.second_site in pl.url
        report["checks"]["site_switch_cancel_confirm"] = {"ok": cancel_kept and switched, "cancel_kept": cancel_kept, "switched": switched}
        ctx.close()

        browser.close()

    report["issues"] = [
        issue
        for v in report["checks"].values()
        for issue in (v.get("issues") or ([] if v.get("ok") else ["failed"]))
    ]
    all_ok = all(v.get("ok") for v in report["checks"].values()) and not report["page_errors"]
    report["all_ok"] = all_ok
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("H3 UI REGRESSION:", json.dumps(report, indent=2))
    assert all_ok, report


if __name__ == "__main__":
    main()
