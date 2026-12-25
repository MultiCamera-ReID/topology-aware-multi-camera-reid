"""Local rehearsal and recovery checks using the approved validation replay."""

import json
import os
from pathlib import Path
from time import perf_counter

from playwright.sync_api import expect, sync_playwright

base = os.getenv("SCOUT_WEB_URL", "http://127.0.0.1:15180").rstrip("/")


def check(page):
    page.set_default_timeout(20000)
    page.goto(base + "/release")
    expect(page.get_by_role("heading", name="Review a release")).to_be_visible()
    expect(page.locator(".metricScroll")).to_contain_text("precision")
    rid = page.get_by_label("Review run").input_value()
    job = page.request.get(base + "/v1/runs/" + rid).json()
    expect(page.locator("main")).to_contain_text(job["model_id"])
    assert job["payload"]["mode"] == "saved"
    page.route("**/v1/runs?*", lambda route: route.abort())
    page.reload()
    expect(page.get_by_role("alert")).to_contain_text("Live data unavailable")
    page.unroute("**/v1/runs?*")
    page.get_by_role("button", name="Retry").click()
    expect(page.locator(".metricScroll")).to_be_visible()
    page.get_by_role("link", name="Offline replay").click()
    expect(page.get_by_text("Frame 8400", exact=False).first).to_be_visible(
        timeout=20000
    )
    page.get_by_role("button", name="Next", exact=True).click()
    expect(page.get_by_text("Frame 8401", exact=False).first).to_be_visible()
    page.get_by_text("Faculty cases", exact=True).first.click()
    expect(page.get_by_text("Top two cosine", exact=False)).to_be_visible(timeout=10000)
    for i in range(1, 4):
        page.get_by_text("Case " + str(i), exact=True).click()
        toggle = page.get_by_text("Reveal annotated reference", exact=True)
        expect(toggle).to_be_visible()
        toggle.click()
        expect(
            page.get_by_role("heading", name="Success")
            .or_(page.get_by_role("heading", name="Failure"))
            .or_(page.get_by_role("heading", name="Ambiguous"))
        ).to_be_visible(timeout=8000)
        toggle.click()
    print("Recovery, offline replay and three reference reveals passed")


def searches(page):
    q = json.loads(Path("artifacts/ui-reference-a51913b/query.json").read_bytes())
    rid = q["run"]["id"]
    page.set_default_timeout(135000)
    page.goto(base + "/search?run=" + rid)
    page.get_by_text("Text search ready", exact=False).wait_for()
    page.locator("#person-description").fill("person wearing a red jacket")
    start = perf_counter()
    page.get_by_text("Search description", exact=True).click()
    page.get_by_text("Text cosine", exact=False).first.wait_for()
    text_time = perf_counter() - start
    page.get_by_text("Clear description", exact=True).click()
    crop = q["journey"]["crops"][0]
    url = f"/v1/runs/{rid}/crops/{crop['key']}/{crop['frame']}"
    start = perf_counter()
    page.evaluate(
        """async url=>{
        const blob=await (await fetch(url)).blob()
        const dt=new DataTransfer()
        dt.items.add(new File([blob],"query.png",{type:blob.type}))
        window.dispatchEvent(new ClipboardEvent("paste",{clipboardData:dt}))
    }""",
        url,
    )
    page.get_by_text("Full image", exact=True).click()
    page.get_by_text("Search crop", exact=True).click()
    page.get_by_text("Image search complete.", exact=False).wait_for()
    image_time = perf_counter() - start
    page.locator(".pv-card").first.click()
    page.get_by_text("Lock person", exact=True).click()
    page.goto(base + "/map?run=" + rid)
    page.get_by_text("Export journey", exact=True).wait_for()
    print(dict(run=rid, text_s=round(text_time, 2), paste_s=round(image_time, 2)))
    with page.expect_download() as download:
        page.get_by_role("button", name="Export journey").click()
        page.get_by_role("button", name="Download PDF").click()
    assert download.value.path().read_bytes().startswith(b"%PDF")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        check(browser.new_page())
        searches(browser.new_page())
        browser.close()
