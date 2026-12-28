"""Check Coverage handoff and direct saved journey review on a prepared site."""

import argparse
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--url", default="http://127.0.0.1:5177")
parser.add_argument("--site", required=True)
parser.add_argument("--request", required=True)
args = parser.parse_args()


def check(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.set_default_timeout(12000)
    page.add_init_script("""(() => {
      window.reportLines = [];
      const draw = CanvasRenderingContext2D.prototype.fillText;
      CanvasRenderingContext2D.prototype.fillText = function (text, ...args) {
        window.reportLines.push(String(text));
        return draw.call(this, text, ...args);
      };
    })()""")
    base = f"{args.url}/v2/sites/{args.site}"
    submitted = []
    page.on(
        "request",
        lambda req: (
            submitted.append(req.url)
            if req.method == "POST" and "/work-requests" in req.url
            else None
        ),
    )

    def tab(name):
        page.get_by_role("navigation").get_by_role(
            "link", name=name, exact=True
        ).click()

    page.goto(f"{args.url}/investigate?site={args.site}")
    prompt = page.get_by_role("textbox", name="What are you looking for?")
    prompt.fill("Original draft: a person wearing a jacket")
    tab("Coverage")
    row = page.locator(".timeline details.panel").first
    row.locator("summary").first.click()
    handoff = row.get_by_role("link", name="Search this interval").first
    query = parse_qs(urlparse(handoff.get_attribute("href")).query)
    handoff.click()
    scoped_prompt = prompt.filter(visible=True)
    expect(scoped_prompt).to_have_value("")
    expect(
        page.get_by_role("button", name="Camera 0", exact=False)
        .filter(visible=True)
        .first
    ).to_be_visible()
    scoped_prompt.fill("A person wearing a jacket")
    with page.expect_response(
        lambda response: response.url == base + "/search-plans"
    ) as plan:
        page.get_by_role("button", name="Plan this search").click()
    data = plan.value.json()
    assert plan.value.ok and data["status"] == "ready", data
    interpretation = data["interpretation"]
    assert interpretation["camera_scope"]["included_camera_ids"] == query["camera"]
    assert plan.value.request.post_data_json["coverage_window"] == {
        "start": query["start"][0],
        "end": query["end"][0],
    }
    assert not submitted
    page.go_back()
    expect(handoff).to_be_visible()
    page.go_forward()
    expect(scoped_prompt).to_have_value("A person wearing a jacket")
    tab("Search")
    expect(scoped_prompt).to_have_value("Original draft: a person wearing a jacket")

    tab("History")
    review = page.locator(f'a[href*="request={args.request}"][href*="journey="]')
    expect(review).to_have_count(1)
    journey_id = parse_qs(urlparse(review.get_attribute("href")).query)["journey"][0]
    saved = page.request.get(
        f"{base}/search-requests/{args.request}/journeys/{journey_id}"
    )
    assert saved.ok
    visit = next(
        key
        for key, verdict in saved.json()["decisions"].items()
        if verdict == "accepted"
    )
    review.click()
    expect(page.get_by_role("button", name="Print or export journey")).to_be_visible()
    expect(
        page.get_by_text("Saved review", exact=False).filter(visible=True).first
    ).to_be_visible()
    markers = page.get_by_role("region", name="Journey map", exact=True)
    marker = markers.locator(f'[data-visit="{visit}"]')
    marker.click()
    footage = page.get_by_role("region", name="Selected footage")
    expect(footage).to_have_attribute("data-visit", visit)
    expect(footage).to_be_visible()
    if width < 740:
        page.get_by_role("button", name="Timeline", exact=True).click()
    timeline = page.get_by_role("region", name="Journey timeline")
    selected = timeline.locator(f'[data-visit="{visit}"]')
    expect(selected).to_have_attribute("aria-pressed", "true")
    selected.click()
    expect(footage).to_have_attribute("data-visit", visit)
    page.get_by_role("button", name="Print or export journey").click()
    for kind in ("PNG", "PDF"):
        with page.expect_download() as download:
            page.get_by_role("button", name=f"Download {kind}", exact=True).click()
        assert download.value.path().stat().st_size > 100
    dialog = page.get_by_role("dialog", name="Journey export preview")
    expect(dialog).to_be_visible()
    lines = page.evaluate("window.reportLines")
    assert any(line.startswith("Saved review ") for line in lines)
    assert sum(line.endswith("|  Accepted sighting") for line in lines[-30:]) == 1
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    footage.get_by_role("button", name="Reject sighting").click()
    expect(page.get_by_text("Unsaved review decisions", exact=True)).to_be_visible()
    page.evaluate("window.reportLines = []")
    page.get_by_role("button", name="Print or export journey").click()
    expect(dialog.get_by_role("img")).to_be_visible()
    lines = page.evaluate("window.reportLines")
    assert "Unsaved review" in lines
    assert not any(line.endswith("|  Accepted sighting") for line in lines)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    print(f"Coverage handoff, draft, History and exports passed at {width}px")
    page.close()


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="msedge")
    for width in (1440, 390):
        check(browser, width)
    browser.close()
