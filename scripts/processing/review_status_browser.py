"""Read-only R10a review regression with intercepted result responses."""

import argparse
from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument("--site", required=True)
parser.add_argument("--url", default="http://127.0.0.1:5177")
args = parser.parse_args()

with sync_playwright() as driver:
    browser = driver.chromium.launch(channel="msedge")
    page = browser.new_page()
    page.set_default_timeout(15000)
    submissions = []
    page.on("request", lambda req: submissions.append(req.url) if req.method == "POST" and req.url.endswith("/submit") else None)
    page.goto(f"{args.url}/history?site={args.site}")
    link = page.get_by_text("Open saved journey", exact=True).first
    link.wait_for()
    url = page.locator('a[href*="request="]:not([href*="journey="])').first.evaluate("el=>el.href")
    results = "**/search-requests/*/results"
    delayed = []
    page.route(results, lambda route: delayed.append(route))
    with page.expect_request(results):
        link.click()
    expect(page.get_by_role("heading", name="Saved journey", exact=True)).to_be_visible()
    expect(page.get_by_text("Print or export journey", exact=True).first).to_be_visible()
    from time import monotonic
    deadline = monotonic() + 10
    while not delayed and monotonic() < deadline:
        page.wait_for_timeout(25)
    assert delayed, "Expected held ranking response"
    delayed[0].fulfill(status=410,json={"detail":"Saved review expired."})
    page.unroute(results)
    page.route(results, lambda route: route.fulfill(status=410,json={"detail":"Saved review expired."}))
    expect(page.get_by_text("Saved review expired.",exact=False).filter(visible=True).first).to_be_visible()
    page.goto(url.split("&journey=")[0])
    expect(page.get_by_text("Expired",exact=True).first).to_be_visible()
    page.unroute(results)
    page.route(results, lambda route: route.fulfill(status=503,json={"detail":"Worker offline"}))
    page.reload()
    retry = page.get_by_text("Retry review",exact=True)
    retry.wait_for()
    page.unroute(results)
    page.route(results, lambda route: route.fulfill(json={"status":"completed","results":[]}))
    retry.click()
    expect(page.get_by_role("heading",name="No matches").first).to_be_visible()
    page.unroute(results)
    page.route(results, lambda route: route.fulfill(json={"status":"partial_results","results":[]}))
    page.reload()
    expect(page.get_by_role("heading",name="Partial results")).to_be_visible()
    page.unroute(results)
    work = "**/work-requests/*"
    for state in ("failed", "paused", "cancelled"):
        page.route(work, lambda route: route.fulfill(json={"status":state,"work_issues":[],"work":{}}))
        page.reload()
        expect(page.get_by_role("heading", name=state.capitalize(), exact=True)).to_be_visible()
        page.unroute(work)
    assert not submissions
    print("Saved journey, expiry, worker retry, empty and partial results passed")
    browser.close()
