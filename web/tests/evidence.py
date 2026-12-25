"""Exercise the saved Step 01 query against the running private validation stack."""

import json
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def check(page):
    ref = Path("artifacts/ui-reference-a51913b")
    baseline = json.loads((ref / "query.json").read_bytes())
    run = baseline["run"]["id"]
    query = baseline["query"]
    root = os.getenv("SCOUT_WEB_URL", "http://127.0.0.1:5173/")
    api = f"{root.rstrip('/')}/v1/runs/{run}"
    ranking = page.request.get(f"{api}/ranking?track={query['track']}")
    assert ranking.json() == baseline["ranking"]
    journey = page.request.get(f"{api}/identities/{query['identity']}")
    assert journey.json() == baseline["journey"]
    directory = page.request.get(f"{api}/people").json()
    for visit in baseline["journey"]["timeline"]:
        assert directory[visit["key"]]["number"] == 237
    page.goto(f"{root}?run={run}&layout=1&page=1&frame=8400")
    url = page.url
    name = "Inspect Person 237 in Camera 01"
    grid = page.locator(".feeds")
    target = grid.get_by_label(name, exact=True)

    def aligned(parent):
        box = parent.get_by_label(name, exact=True).bounding_box()
        image = parent.locator("img").bounding_box()
        x, y, right, bottom = query["detection"]["box"]
        sx, sy = image["width"] / query["width"], image["height"] / query["height"]
        assert abs(sx - sy) < 0.001
        assert abs(box["x"] - image["x"] - x * sx) < 1
        assert abs(box["y"] - image["y"] - y * sy) < 1
        assert abs(box["width"] - (right - x) * sx) < 1
        assert abs(box["height"] - (bottom - y) * sy) < 1

    aligned(grid)
    target.click()
    panel = page.get_by_role("dialog", name="Person evidence")
    panel.get_by_text("Person 237", exact=True).first.wait_for()
    page.wait_for_function("document.querySelectorAll('.ranks li').length===20")
    review = panel.locator(".pairReview")
    expect(review.locator(".pairRow")).to_have_count(10)
    expect(review).to_contain_text("Identity confidence unavailable")
    first = review.locator(".pairRow").first
    expect(first).to_contain_text("Topology #1 ")
    first.locator("summary").click()
    expect(first).to_contain_text("Raw cosine")
    expect(first).to_contain_text("Adjacency")
    expect(first).to_contain_text("Original decision")
    review.get_by_label("Sort candidates").select_option("appearance")
    expect(first).to_contain_text("Appearance #1 ")
    review.get_by_text("Next candidates").click()
    expect(first).to_contain_text("Appearance #11 ")
    page.wait_for_function(
        """Array.from(document.querySelectorAll('.crops img'))
        .filter(i=>i.naturalWidth).length===12"""
    )
    visits = panel.locator(".visits section")
    assert visits.count() == len(baseline["journey"]["timeline"])
    for i, visit in enumerate(baseline["journey"]["timeline"]):
        text = visits.nth(i).inner_text()
        assert f"Camera {visit['camera']:02d}" in text
        assert f"{visit['start']:.3f}" in text
    panel.get_by_text("Original top ten rankings").click()
    for i, mode in enumerate(("appearance", "combined")):
        for j, item in enumerate(baseline["ranking"][mode]):
            result = panel.locator(".ranks section").nth(i).locator("li").nth(j)
            score = item["variants"][mode][0]
            expected = "Filtered" if score is None else f"{score:.3f}"
            assert expected in result.inner_text()
    panel.get_by_text("All recorded decisions").click()
    panel.locator("details li").first.wait_for()
    assert query["track"] not in panel.inner_text()
    page.go_back()
    panel.wait_for(state="hidden")
    assert page.url == url
    assert target.get_attribute("aria-pressed") == "true"
    page.get_by_label("Expand Camera 01").click()
    dialog = page.get_by_role("dialog", name="Full screen camera")
    aligned(dialog)
    page.set_viewport_size(dict(width=390, height=844))
    aligned(dialog)
    dialog.get_by_label("People in view").select_option(value=query["track"])
    panel.locator(".visits .origin").wait_for()
    assert panel.evaluate("e=>e.scrollWidth<=e.clientWidth")
    panel.get_by_text("Back to cameras").click()
    panel.wait_for(state="hidden")
    aligned(dialog)
    page.keyboard.press("Escape")
    dialog.wait_for(state="hidden")
    page.get_by_text("Hide boxes").click()
    assert grid.locator(".box").count() == 0
    page.get_by_text("Show boxes").click()
    aligned(grid)


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        tab = browser.new_page(viewport=dict(width=1440, height=960))
        tab.set_default_timeout(8000)
        check(tab)
        browser.close()
        print("Reference journey and overlay checks passed")
