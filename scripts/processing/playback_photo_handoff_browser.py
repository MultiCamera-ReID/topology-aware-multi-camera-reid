"""Verify frame handoff and cancellation on a populated development archive."""

import argparse

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument("--site", required=True)
parser.add_argument("--url", default="http://127.0.0.1:5177")
args = parser.parse_args()
with sync_playwright() as driver:
    browser = driver.chromium.launch(channel="msedge")
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.clock.install()
    page.set_default_timeout(20000)
    expect.set_options(timeout=30000)
    errors = []
    posts = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request", lambda r: posts.append(r.url) if r.url.endswith("/submit") else None
    )
    page.goto(f"{args.url}/investigate?site={args.site}")
    page.locator("textarea").first.fill("Keep this draft")

    def click(name):
        page.get_by_role("button", name=name, exact=True).first.click()

    def tab(name):
        page.locator("nav").get_by_text(name, exact=True).click()

    tab("Cameras")
    page.get_by_label("Expand Camera 0", exact=True).click()
    wall = page.locator("video:visible").first
    page.wait_for_function(
        "document.querySelector('video[data-workspace-clock]')?.currentTime>0.25"
    )
    click("Pause all")
    page.wait_for_function(
        """() => {
          const video = document.querySelector("video[data-workspace-clock]");
          return video?.readyState >= 2 && !video.seeking;
        }"""
    )
    page.wait_for_timeout(500)
    width, height = wall.evaluate("v=>[v.videoWidth,v.videoHeight]")
    before = wall.evaluate("v=>v.currentTime")
    click("Find this person")
    expect(page.locator(".paused-source")).to_contain_text("Camera 0")
    frame_key = page.evaluate("history.state.archiveWorkspace")
    tab("Coverage")
    tab("Search")
    assert page.evaluate("history.state.archiveWorkspace") == frame_key
    expect(page.locator("textarea:visible").first).to_have_value("")
    assert "frame" not in page.url and "photo" not in page.url
    numbered = page.locator(".photo-numbers button").first
    retry = page.get_by_role("button", name="Retry detection")
    expect(numbered.or_(retry).first).to_be_visible(timeout=45000)
    if retry.is_visible():
        retry.click()
    expect(numbered).to_be_visible(timeout=45000)
    chart = page.locator(".person-preview-card")
    first_box = page.get_by_role("button", name="Select person 1", exact=True)
    first_box.dispatch_event("pointerover", {"pointerType": "mouse"})
    expect(chart.get_by_role("img", name="Enlarged crop of person 1")).to_be_visible()
    background = first_box.evaluate("el=>getComputedStyle(el).backgroundColor")
    assert background == "rgba(0, 0, 0, 0)"
    page.get_by_role("button", name="Choose number 2", exact=True).focus()
    expect(chart.get_by_role("img", name="Enlarged crop of person 2")).to_be_visible()
    number = page.get_by_role("button", name="Choose number 1", exact=True)
    number.dispatch_event("pointerdown", {"pointerType": "touch"})
    number.dispatch_event("click", {"detail": 1})
    expect(chart.get_by_role("img", name="Enlarged crop of person 1")).to_be_visible()
    expect(page.get_by_text("Person selected", exact=True)).to_have_count(0)
    click("Use this person")
    expect(page.get_by_text("Person selected", exact=True)).to_be_visible()
    click("Set date and time")
    for index, value in enumerate(["12:45", "12:46"]):
        page.locator("input[type=datetime-local]:visible").nth(index).fill(
            "2026-12-25T" + value
        )
    tab("Coverage")
    tab("Search")
    expect(page.get_by_text("Person selected", exact=True)).to_be_visible()
    click("Resume previous search")
    expect(page.locator("textarea:visible").first).to_have_value("Keep this draft")
    page.get_by_role("button", name="Resume paused frame").click()
    page.go_back()
    expect(page.locator("textarea:visible").first).to_have_value("Keep this draft")
    page.go_forward()
    assert page.evaluate("history.state.archiveWorkspace") == frame_key
    expect(page.get_by_text("Person selected", exact=True)).to_be_visible()
    expect(page.locator("input[type=datetime-local]:visible").first).to_have_value(
        "2026-12-25T12:45"
    )
    with page.expect_response("**/search-plans",timeout=65000) as preview:
        click("Review search")
    scope = preview.value.json()["interpretation"]
    assert len(scope["camera_scope"]["included_camera_ids"]) == 8
    assert scope["input_mode"] == "image"
    expect(page.locator(".start-search")).to_be_enabled()
    assert not posts
    click("Cancel and return to playback")
    assert (
        wall.evaluate("v=>v.paused")
        and abs(wall.evaluate("v=>v.currentTime") - before) < 0.001
    )
    tab("Search")
    expect(page.locator("textarea:visible").first).to_have_value("Keep this draft")
    tab("Cameras")
    # Keep server selection real. Vary only the local detector response.
    detection = "**/search-photo/detect"
    responses = []
    page.on(
        "response",
        lambda r: responses.append(r.status) if r.url.endswith("/clear") else None,
    )
    page.route(
        detection,
        lambda route: route.fulfill(status=503, json={"detail": "Worker offline"}),
    )
    click("Find this person")
    expect(page.get_by_role("alert")).to_contain_text("Worker offline")
    page.unroute(detection)

    def single(route):
        route.fulfill(
            json={
                "width": width,
                "height": height,
                "boxes": [[1, 1, width // 3, height - 2]],
            }
        )

    page.route(detection, single)
    click("Retry detection")
    expect(page.get_by_text("Person selected", exact=True)).to_be_visible()
    expect(page.locator(".paused-source time")).to_have_count(1)
    assert page.evaluate("""() => {
        const keys = [...Object.keys(sessionStorage), ...Object.keys(localStorage)];
        return keys.every(k=> !/frame[.]jpg|photo-reference/i.test(k));
    }""")
    tab("Coverage")
    page.clock.fast_forward(15 * 60 * 1000 + 1)
    tab("Search")
    expect(page.get_by_text("Attach the photo again").first).to_be_visible()
    expect(page.get_by_text("Person selected", exact=True)).to_have_count(0)
    click("Cancel and return to playback")
    page.unroute(detection)
    # 1. Native stream path using client-side canvas capture (no /frame request)
    click("Play footage")
    dialog = page.locator("dialog[open]")
    player = dialog.locator("video")
    page.wait_for_function(
        "document.querySelector('dialog[open] video')?.readyState>=2",
        timeout=60000,
    )
    assert "/stream" in player.evaluate("v=>v.currentSrc")
    player.evaluate("v=>v.pause()")
    page.wait_for_timeout(350)
    prior = player.evaluate("v=>v.currentTime")
    page.route(
        "**/search-photo/detect",
        lambda route: route.fulfill(json={"boxes": [], "width": 1920, "height": 1080}),
    )
    page.set_viewport_size({"width": 390, "height": 844})
    frame_requests = []
    page.on(
        "request",
        lambda r: frame_requests.append(r.url) if "/frame?" in r.url else None,
    )
    dialog.get_by_role("button", name="Find this person").click()
    expect(page.get_by_text("No person detected", exact=False).first).to_be_visible()
    assert not frame_requests, (
        f"Native stream path unexpectedly called /frame: {frame_requests}"
    )
    click("Crop")
    page.get_by_role("slider", name="Left").press("ArrowRight")
    click("Use crop")
    expect(page.get_by_text("Person selected", exact=True)).to_be_visible()
    click("Cancel and return to playback")
    expect(dialog).to_be_visible()
    assert (
        player.evaluate("v=>v.paused")
        and abs(player.evaluate("v=>v.currentTime") - prior) < 0.001
    )
    dialog.get_by_role("button", name="Close playback").click()

    # 2. Converted playback fallback path using the server /frame endpoint
    page.route(
        "**/archive/*/stream*",
        lambda route: route.fulfill(
            status=415, json={"detail": "Converted preview required"}
        ),
    )
    click("Play footage")
    expect(dialog).to_be_visible()
    page.wait_for_function(
        """() => {
          const v = document.querySelector('dialog[open] video');
          return v && v.readyState >= 2 && v.currentSrc.includes('/playback');
        }""",
        timeout=60000,
    )
    player.evaluate("v=>v.pause()")
    page.wait_for_timeout(350)
    prior_converted = player.evaluate("v=>v.currentTime")
    page.route("**/frame?*", lambda route: route.fulfill(status=422, json={}))
    dialog.get_by_role("button", name="Find this person").click()
    expect(dialog.get_by_role("alert")).to_contain_text("unavailable")
    assert player.evaluate("v=>v.paused")
    page.unroute("**/frame?*")
    with page.expect_response("**/frame?*") as still:
        dialog.get_by_role("button", name="Find this person").click()
    assert still.value.ok, still.value.status
    assert still.value.headers["cache-control"].endswith("no-store")
    expect(page.get_by_text("No person detected", exact=False).first).to_be_visible()
    click("Crop")
    page.get_by_role("slider", name="Left").press("ArrowRight")
    click("Use crop")
    expect(page.get_by_text("Person selected", exact=True)).to_be_visible()
    click("Cancel and return to playback")
    expect(dialog).to_be_visible()
    assert (
        player.evaluate("v=>v.paused")
        and abs(player.evaluate("v=>v.currentTime") - prior_converted) < 0.001
    )
    page.unroute("**/archive/*/stream*")
    assert responses and all(value < 400 for value in responses)
    assert not posts and not errors, errors
    print("Frame review, paused wall, expiry, cancellation and draft passed")
    browser.close()
