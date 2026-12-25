"""Check saved calibration and simulate estimates without changing saved runs."""

import os

from playwright.sync_api import expect, sync_playwright


def check(page):
    root = os.getenv("SCOUT_WEB_URL", "http://127.0.0.1:5173").rstrip("/")
    runs = page.request.get(root + "/v1/runs?limit=100").json()
    rid = next(r["id"] for r in runs if r["payload"]["mode"] == "saved")
    url = root + "/map?run=" + rid
    page.goto(url)
    expect(page.locator(".routeEvidence")).to_contain_text("Calibrated gap")
    graph = page.request.get(root + "/v1/runs/" + rid + "/topology").json()
    graph["graph"].update(version="estimated-video-v1", state="estimated")
    graph["edges"] = [
        dict(
            source=0,
            target=1,
            adjacent=True,
            overlap=False,
            seconds=[4, 5, 6],
            transitions=3,
            simultaneous=0,
            uncertainty="high",
            exit={"lower-left": 3},
        ),
        dict(
            source=1,
            target=2,
            adjacent=True,
            overlap=True,
            simultaneous=4,
            transitions=0,
            uncertainty="high",
        ),
    ]
    page.route("**/topology", lambda route: route.fulfill(json=graph))
    page.reload()
    buttons = page.locator(".routeChoices button")
    expect(buttons).to_have_count(2)
    panel = page.locator(".routeEvidence")
    buttons.last.hover()
    expect(panel).to_contain_text("4 synchronized matches")
    buttons.first.focus()
    expect(panel).to_contain_text("Median 5.00 s")
    expect(panel).to_contain_text("lower-left (3)")
    expect(page.locator(".nodeNames")).to_contain_text("No supported link")
    graph["edges"] = []
    graph["graph"]["state"] = "insufficient_evidence"
    page.set_viewport_size({"width": 390, "height": 840})
    page.reload()
    expect(page.locator(".graphLayout")).to_contain_text("Insufficient evidence")
    expect(buttons).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        check(browser.new_page())
        browser.close()
