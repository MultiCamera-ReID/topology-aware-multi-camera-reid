"""Exercise R9e with a disposable API database and simulated generation results."""

import argparse
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--url", required=True)
parser.add_argument("--isolated-api", required=True)
args = parser.parse_args()
if args.url.rstrip("/") == args.isolated_api.rstrip("/"):
    parser.error("Provide a separate disposable API instance for write operations.")

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="msedge")
    api = playwright.request.new_context(base_url=args.isolated_api)

    def call(method, path, data=None):
        response = api.fetch(path, method=method, data=data)
        assert response.ok, response.text()
        return response.json()

    site = call(
        "POST",
        "/v2/sites",
        {
            "name": f"R9e browser {uuid4().hex[:8]}",
            "timezone": "UTC",
        },
    )["id"]
    root = f"/v2/sites/{site}"
    topology = root + "/topology"
    a, b, c = [
        call("POST", root + "/cameras", {"name": name})["id"]
        for name in ("North", "South", "East")
    ]
    edge = {
        "source_camera_id": a,
        "target_camera_id": b,
        "relationship": "transition",
        "travel_seconds": [12, 25, 48],
        "uncertainty": "medium",
        "provenance": "operator check",
    }
    layout = {a: {"x": 140, "y": 120}, b: {"x": 410, "y": 260}, c: {"x": 580, "y": 440}}
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.route(
        "**/v2/**",
        lambda route: route.fulfill(
            response=route.fetch(
                url=args.isolated_api + "/v2/" + route.request.url.split("/v2/", 1)[1]
            )
        ),
    )

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def panel(name):
        return page.get_by_role("region", name=name, exact=True)

    url = args.url + "/topology?site=" + site
    page.goto(url)
    button("Version history").click()
    expect(
        panel("Version history").get_by_text("No published map yet.")
    ).to_be_visible()
    page.keyboard.press("Escape")
    expect(button("Version history")).to_be_focused()

    call("POST", topology, {"expected_revision": 0, "edges": [edge], "layout": layout})
    call("PUT", topology + "/search", {"revision": 1, "expected_version": 0})
    call(
        "POST",
        topology,
        {
            "expected_revision": 1,
            "edges": [dict(edge, travel_seconds=[14, 28, 52])],
            "layout": layout,
        },
    )
    original = call("GET", topology + "/search")
    page.evaluate("sessionStorage.clear()")
    page.reload()
    expect(page.locator(".site-map-direction").first).to_be_visible()
    viewport = page.locator(".site-map-viewport")
    board = page.locator(".site-map-board")
    before = board.get_attribute("style")
    viewport.dispatch_event(
        "wheel", {"ctrlKey": True, "deltaY": -40, "cancelable": True}
    )
    expect(board).not_to_have_attribute("style", before)
    zoom = board.get_attribute("style")

    page.locator(".site-map-connection-list button").first.click()
    button("Protect manual link").click()
    expect(button("Remove protection")).to_be_visible()
    button("Keep suggesting").click()
    expect(
        panel("Keep suggesting").get_by_text("Automatic suggestions off")
    ).to_be_visible()
    expect(button("Save automatic check settings")).to_be_hidden()
    button("Configure checks").click()
    expect(button("Save automatic check settings")).to_be_visible()
    button("Version history").click()
    expect(panel("Keep suggesting")).to_be_hidden()
    expect(panel("Version history").get_by_text("Latest", exact=True)).to_be_visible()
    expect(
        panel("Version history").get_by_text("Used for search", exact=True)
    ).to_be_visible()
    button("Inspect revision 2").click()
    expect(page.get_by_text("Changes from revision 1 to 2")).to_be_visible()
    page.keyboard.press("Escape")
    expect(board).to_have_attribute("style", zoom)
    button("List view").click()
    expect(viewport).to_be_hidden()
    button("Diagram view").click()

    check = {
        "id": str(uuid4()),
        "state": "review",
        "pairs_done": 0,
        "pairs_total": 1,
        "review": {
            "coverage": [
                {
                    "camera_id": a,
                    "covered_seconds": 30,
                    "missing_seconds": 30,
                    "index_gaps": [
                        {
                            "starts_at": "2026-01-01T00:00:30Z",
                            "ends_at": "2026-01-01T00:01:00Z",
                            "reason": "unindexed",
                        }
                    ],
                }
            ],
            "track_counts": {a: 3, b: 3},
            "sample_counts": {a: 3, b: 3},
            "starts_at": "2026-01-01T00:00:00Z",
            "ends_at": "2026-01-01T00:01:00Z",
            "comparisons": 9,
            "estimated_seconds": 1,
            "clocks_verified": True,
            "temporary_bytes": 10,
            "retained_bytes": 10,
            "free_bytes": 100,
            "reserve_bytes": 10,
            "reason": None,
        },
    }
    queued = dict(check, state="queued")
    cancelled = dict(check, state="cancelled")
    proposals = [
        dict(
            edge,
            source_camera_id=source,
            target_camera_id=target,
            uncertainty="high",
            support=3,
            examples=[],
        )
        for source, target in ((b, c), (c, a))
    ]
    done = dict(
        check,
        state="completed",
        result={
            "suggestions": proposals,
            "metrics": {},
            "weak_routes": 0,
        },
    )
    route_prefix = "**" + topology + "/generation"
    page.route(route_prefix + "/preview", lambda route: route.fulfill(json=check))
    page.route(
        route_prefix + "/" + check["id"] + "/start",
        lambda route: route.fulfill(json=queued),
    )
    page.route(
        route_prefix + "/" + check["id"] + "/cancel",
        lambda route: route.fulfill(json=cancelled),
    )
    page.route(
        route_prefix + "/" + check["id"], lambda route: route.fulfill(json=queued)
    )
    button("Suggest once").click()
    page.get_by_label("Start (UTC)").fill("2026-01-01T00:00:00")
    page.get_by_label("End (UTC)").fill("2026-01-01T00:01:00")
    page.get_by_role("checkbox", name="I verified").check()
    button("Check coverage and cost").click()
    expect(page.get_by_text("Coverage and estimated cost")).to_be_visible()
    page.get_by_text("See coverage gaps", exact=True).click()
    button("Start one-time check").click()
    expect(
        page.get_by_role("progressbar", name="Camera pairs compared")
    ).to_be_visible()
    button("Cancel check").click()
    assert not call("GET", topology + "/updates")["enabled"]
    page.route(route_prefix, lambda route: route.fulfill(json=[done]))
    page.reload()
    button("Suggest once").click()
    panel("Suggest once").get_by_role("button", name="Review South").click()
    button("Accept into draft").click()
    expect(page.get_by_text("2 connections in draft", exact=False)).to_be_visible()
    button("Suggest once").click()
    panel("Suggest once").get_by_role("button", name="Review East").click()
    button("Reject suggestion").click()
    button("Keep suggesting").click()
    page.get_by_text("Suggestion decisions", exact=True).click()
    button("Restore for review").click()
    expect(button("Restore for review")).to_be_hidden()

    call(
        "PUT",
        topology + "/updates",
        {
            "enabled": True,
            "camera_ids": [a, b],
            "lookback_hours": 1,
            "clocks_verified": True,
        },
    )
    button("Pause automatic suggestions").click()
    expect(
        panel("Keep suggesting").get_by_text(
            "Automatic suggestions paused.", exact=True
        )
    ).to_be_visible()
    paused = call("GET", topology + "/updates")
    assert not paused["enabled"] and paused["protected"]
    call("POST", topology, {"expected_revision": 2, "edges": [edge], "layout": layout})
    page.reload()
    expect(
        page.get_by_text("This draft is based on revision 2.", exact=False)
    ).to_be_visible(timeout=20000)
    button("Version history").click()
    button("Inspect revision 1").click()
    page.once("dialog", lambda dialog: dialog.dismiss())
    button("Restore into draft").click()
    expect(panel("Version history")).to_be_visible()
    page.once("dialog", lambda dialog: dialog.accept())
    button("Restore into draft").click()
    expect(page.get_by_text("Revision 1 restored into the draft.")).to_be_visible()
    assert call("GET", topology + "/search") == original

    page.set_viewport_size({"width": 390, "height": 844})
    button("Suggest once").click()
    expect(panel("Suggest once")).to_be_visible()
    assert (
        panel("Suggest once").evaluate("(e) => getComputedStyle(e).position") == "fixed"
    )
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    button("Close map panel").click()
    expect(button("Suggest once")).to_be_focused()
    print(
        "Map toolbar, generation controls, decisions, revision and mobile checks passed"
    )
    browser.close()
