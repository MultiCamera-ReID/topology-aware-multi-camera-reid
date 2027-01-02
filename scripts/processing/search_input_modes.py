"""Check three query modes on a development site. Adds three History entries."""
import argparse

import cv2
from playwright.sync_api import expect, sync_playwright

args = argparse.ArgumentParser()
args.add_argument("--clip", required=True)
args.add_argument("--site", required=True)
args.add_argument("--url", default="http://127.0.0.1:5177")
options = args.parse_args()
driver = sync_playwright().start()
b = driver.chromium.launch(channel="msedge")
p = b.new_page(viewport={"width": 390, "height": 844})
p.set_default_timeout(30000)
expect.set_options(timeout=30000)
errors = []
p.on("pageerror", lambda error: errors.append(str(error)))
url = f"{options.url}/investigate?site={options.site}"


def click(name):
    p.get_by_role("button", name=name, exact=True).first.click()


cap = cv2.VideoCapture(options.clip)
success, frame = cap.read()
cap.release()
if not success:
    raise ValueError("Unable to read the development clip")
photo = dict(
    name="group.jpg",
    mimeType="image/jpeg",
    buffer=cv2.imencode(".jpg", frame)[1].tobytes(),
)
for mode in ["text", "image", "combined"]:
    p.goto(url)
    if mode != "image":
        p.locator("textarea").first.fill("A person wearing a blue jacket")
    if mode != "text":
        with p.expect_file_chooser() as chooser:
            click("Share image")
        chooser.value.set_files(photo)
        click("Choose number 1")
        click("Use this person")
        expect(p.get_by_text("Person selected", exact=True)).to_be_visible()
    click("Set date and time")
    for i, t in enumerate(["12:45", "12:47"]):
        p.locator("input[type=datetime-local]:visible").nth(i).fill("2026-12-25T" + t)
    with p.expect_response("**/search-plans") as plan:
        click("Review search")
    data = plan.value.json()
    print(
        mode,
        data.get("status"),
        data.get("interpretation", {}).get("input_mode"),
        flush=True,
    )
    assert data["interpretation"]["input_mode"] == mode
    requests = []

    def capture(req, requests=requests):
        if req.url.endswith("/submit"):
            requests.append(req.url)

    p.on("request", capture)
    with (
        p.expect_response("**/results", timeout=90000) as response,
        p.expect_response("**/submit") as accepted,
    ):
        p.locator(".start-search").click()
    submitted = accepted.value.json()
    assert len(requests) == 1 and submitted["indexed_only"]
    assert submitted["plan_id"] == data["processing"]["plan_id"]
    assert not submitted["work"]["queued"] and not submitted["work"]["leased"]
    scope = submitted["interpretation"]
    for key in ("camera_scope", "time_range", "topology_revision"):
        assert scope[key] == data["interpretation"][key]
    p.remove_listener("request", capture)
    results = response.value.json()
    print(response.value.status, len(results.get("results", [])), flush=True)
    assert results["input_mode"] == mode and results["results"]
    expect(p.locator(".match-grid .match-card").first).to_be_visible()
    click("List")
    expect(p.locator(".match-list .match-card").first).to_be_visible()
    click("Grid")
    card = p.locator(".match-card").first
    expect(card.get_by_role("button", name="Lock person")).to_be_visible()
    card.get_by_text("Why this result?").click()
    expect(card.get_by_text("Similarity ranks", exact=False)).to_be_visible()
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
assert not errors, errors
b.close()
driver.stop()
