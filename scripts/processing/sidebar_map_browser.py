"""Repeatable regression check: unsaved Camera map edit, pan/zoom, sidebar collapse/expand, navigation and Undo."""

import argparse
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:5177")
    parser.add_argument("--isolated-api", default="http://127.0.0.1:8052")
    parser.add_argument("--channel", default="msedge")
    args = parser.parse_args()

    if args.url.rstrip("/") == args.isolated_api.rstrip("/"):
        parser.error("Provide a separate disposable API instance for write operations.")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel=args.channel)
        api = p.request.new_context(base_url=args.isolated_api)

        def call(method: str, path: str, data=None):
            resp = api.fetch(path, method=method, data=data)
            assert resp.ok, f"{method} {path} -> {resp.status}: {resp.text()}"
            return resp.json()

        site = call(
            "POST",
            "/v2/sites",
            {"name": f"Sidebar map regression {uuid4().hex[:6]}", "timezone": "UTC"},
        )["id"]
        call("POST", f"/v2/sites/{site}/cameras", {"name": "Cam North"})
        call("POST", f"/v2/sites/{site}/cameras", {"name": "Cam South"})

        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        page = ctx.new_page()
        page.route(
            "**/v2/**",
            lambda route: route.fulfill(
                response=route.fetch(
                    url=args.isolated_api + "/v2/" + route.request.url.split("/v2/", 1)[1]
                )
            ),
        )

        page.goto(f"{args.url.rstrip('/')}/topology?site={site}", wait_until="domcontentloaded")
        cam_panel = page.get_by_role("complementary", name="Camera locations")
        expect(cam_panel.get_by_role("button", name="Cam North")).to_be_visible(timeout=20000)

        # Make an unsaved edit: place Cam North and Cam South
        cam_panel.get_by_role("button", name="Cam North").click()
        cam_panel.get_by_role("button", name="Cam South").click()
        expect(page.get_by_text("Draft changes are unsaved")).to_be_visible()

        # Zoom in and pan the map viewport
        page.get_by_role("button", name="Zoom in", exact=True).click()
        page.get_by_role("button", name="Zoom in", exact=True).click()
        zoom_label = page.get_by_role("button", name="Reset map zoom").inner_text().strip()
        assert zoom_label != "80%", f"Expected zoom change, got {zoom_label}"
        vp_before = page.evaluate("""() => {
            const v = document.querySelector('.site-map-viewport');
            v.scrollTo(120, 60);
            return [v.scrollLeft, v.scrollTop];
        }""")
        assert vp_before[0] > 0 or vp_before[1] > 0, f"Viewport did not scroll: {vp_before}"

        # Collapse sidebar -> verify edit, zoom, viewport & unsaved warning survive
        collapse = page.get_by_role("button", name="Collapse sidebar", exact=True)
        collapse.click()
        expect(page.get_by_role("button", name="Expand sidebar", exact=True)).to_be_focused()
        page.wait_for_timeout(240)
        assert page.evaluate("() => Math.round(document.querySelector('.arc > aside').getBoundingClientRect().width)") == 68
        expect(page.get_by_text("Draft changes are unsaved")).to_be_visible()
        assert page.get_by_role("button", name="Reset map zoom").inner_text().strip() == zoom_label
        vp_collapsed = page.evaluate("() => { const v = document.querySelector('.site-map-viewport'); return [v.scrollLeft, v.scrollTop]; }")
        assert vp_collapsed == vp_before, f"Viewport changed on collapse: {vp_before} -> {vp_collapsed}"

        # Expand sidebar -> verify edit, zoom, viewport & unsaved warning survive
        page.get_by_role("button", name="Expand sidebar", exact=True).click()
        expect(page.get_by_role("button", name="Collapse sidebar", exact=True)).to_be_focused()
        page.wait_for_timeout(240)
        assert page.evaluate("() => Math.round(document.querySelector('.arc > aside').getBoundingClientRect().width)") == 210
        expect(page.get_by_text("Draft changes are unsaved")).to_be_visible()
        assert page.get_by_role("button", name="Reset map zoom").inner_text().strip() == zoom_label
        vp_expanded = page.evaluate("() => { const v = document.querySelector('.site-map-viewport'); return [v.scrollLeft, v.scrollTop]; }")
        assert vp_expanded == vp_before, f"Viewport changed on expand: {vp_before} -> {vp_expanded}"

        # Verify unsaved warning triggers on Refresh (Cancel keeps edit intact)
        dialogs = []
        page.once("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
        page.get_by_role("button", name="Refresh").click()
        assert dialogs and "Camera map edits" in dialogs[0], f"Unexpected dialog: {dialogs}"
        expect(page.get_by_text("Draft changes are unsaved")).to_be_visible()

        # Navigate away to Storage and back -> verify state, viewport and Undo still work
        nav = page.get_by_role("navigation", name="Main navigation")
        nav.get_by_role("link", name="Storage", exact=True).click()
        expect(page.locator("main .archive-ops[aria-labelledby='storage-heading']")).to_be_visible(timeout=15000)
        nav.get_by_role("link", name="Camera map", exact=True).click()
        expect(page.get_by_text("Draft changes are unsaved")).to_be_visible()
        assert page.get_by_role("button", name="Reset map zoom").inner_text().strip() == zoom_label
        vp_returned = page.evaluate("() => { const v = document.querySelector('.site-map-viewport'); return [v.scrollLeft, v.scrollTop]; }")
        assert vp_returned == vp_before, f"Viewport changed after tab switch: {vp_before} -> {vp_returned}"

        # Undo removes Cam South, then Undo removes Cam North -> back to clean draft
        expect(page.locator(".site-map-node")).to_have_count(2)
        page.get_by_role("button", name="Undo", exact=True).click()
        expect(page.locator(".site-map-node")).to_have_count(1)
        page.get_by_role("button", name="Undo", exact=True).click()
        expect(page.locator(".site-map-node")).to_have_count(0)
        expect(page.get_by_text("No draft changes")).to_be_visible()

        page.unroute_all(behavior="ignoreErrors")
        ctx.close()
        browser.close()
    print("Sidebar + Camera map edit, pan/zoom, warning, tab return and Undo regression passed.")


if __name__ == "__main__":
    main()
