"""R8h read-only camera wall rehearsal with simulated channel IDs."""

from datetime import datetime, timedelta

from playwright.sync_api import expect, sync_playwright

channels = [0, 2, *range(5, 25)]


def check_selection(page, api):
    schedules = api + "/indexing-schedules"
    sample = page.request.get(schedules + "/coverage").json()["cameras"][0]
    items = [
        dict(sample, camera_id=str(i), name=f"Simulated {i}", paused=False)
        for i in channels
    ]
    page.route(schedules + "/coverage", lambda r: r.fulfill(json={"cameras": items}))
    # Inspect the actual bulk payload without changing the registered cameras.
    page.route(schedules + "/pause-cameras", lambda r: r.fulfill(json={}))
    page.get_by_role("link", name="Setup", exact=True).click()
    panel = page.locator(".index-cameras")

    def click(name):
        panel.get_by_role("button", name=name, exact=True).click()

    def verify(expected):
        expect(
            panel.get_by_text(f"{len(expected)} selected", exact=True)
        ).to_be_visible()
        with page.expect_request(schedules + "/pause-cameras") as sent:
            click("Pause selected")
        body = sent.value.post_data_json
        assert body["paused"] and sorted(map(int, body["camera_ids"])) == expected

    click("Manage several cameras")
    click("Select this page")
    verify(channels[:8])
    click("Next page")
    click("Next page")
    click("Select this page")
    verify(channels[:8] + channels[16:])
    click("Clear selection")
    field = panel.get_by_role("searchbox")
    field.fill("Simulated 1")
    click("Select all matching")
    verify(list(range(10, 20)))
    field.fill("")
    click("Select all matching")
    verify(channels)
    print("Simulated page, cross-page, filtered and full indexing IDs passed")


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge")
    page = browser.new_page()
    page.set_default_timeout(6000)
    origin = "http://127.0.0.1:5177"
    sites = page.request.get(origin + "/v2/sites").json()
    site = next(s["id"] for s in sites if "Eight Camera Playback" in s["name"])
    api = origin + "/v2/sites/" + site
    info = page.request.get(api).json()
    assert len(info["cameras"]) == 8
    url = origin + "/?site=" + site
    page.goto(url)
    tiles = page.locator(".cameraTile .tileInfo > .line > strong")
    expect(tiles).to_have_count(8)
    print("Local camera inventory", tiles.all_inner_texts())
    clock = page.locator(".wallClock")
    page.get_by_text("Pause all", exact=True).click()
    page.get_by_text("Restart", exact=True).click()
    start_time = clock.inner_text()
    expect(page.locator(".cameraTile time")).to_have_text([start_time] * 8)
    page.get_by_text("Play all", exact=True).click()
    expect(clock).not_to_have_text(start_time)
    page.get_by_text("Pause all", exact=True).click()
    paused = clock.inner_text()
    expect(page.locator(".cameraTile time")).to_have_text([paused] * 8)
    page.wait_for_function(
        """() => {
        const videos = Array.from(document.querySelectorAll('.cameraTile video'));
        const slider = document.querySelector('.wallPanel input[type=range]');
        const target = Number(slider.value)/10;
        return videos.length === 8 && videos.every(v => v.readyState >= 2 &&
            v.paused && !v.seeking && Math.abs(v.currentTime - target) < 0.1);
    }""",
        timeout=30000,
    )
    print("Shared display clock", start_time, paused)
    info["locations"] = [{"id": "gate", "name": "Test gate", "parent_id": None}]
    info["cameras"] = [
        dict(
            info["cameras"][0],
            id=str(i),
            name=f"Simulated {i}",
            location_id="gate" if i in (0, 12, 24) else None,
        )
        for i in channels
    ]
    page.route(api, lambda route: route.fulfill(json=info))
    archive = page.request.get(api + "/archive").json()
    sample = archive["recordings"][0]
    recordings = [dict(sample, camera=str(i)) for i in channels]
    late = datetime.fromisoformat(sample["start"]) + timedelta(seconds=30)
    recordings[-1]["start"] = late.isoformat()
    page.route(
        api + "/archive*",
        lambda r: r.fulfill(json=dict(archive, recordings=recordings)),
    )
    page.reload()
    page.get_by_text("Pause all", exact=True).click()
    page.get_by_text("Restart", exact=True).click()
    for start in (0, 8, 16):
        if start:
            page.get_by_text("Next cameras", exact=True).click()
        expect(tiles).to_have_text(
            [f"Simulated {i}" for i in channels[start : start + 8]]
        )
        expect(clock).to_have_text(start_time)
    expect(page.locator(".cameraTile").last).to_contain_text("Next footage at")
    slider = page.locator(".wallPanel input[type=range]")
    slider.press("End")
    expect(page.locator(".cameraTile time")).to_have_count(6)
    location = page.get_by_label("Filter by location")
    location.select_option("gate")
    expect(tiles).to_have_text(["Simulated 0", "Simulated 12", "Simulated 24"])
    page.get_by_label("Filter cameras").fill("Simulated 24")
    expect(tiles).to_have_text(["Simulated 24"])
    location.select_option("unassigned")
    expect(tiles).to_have_count(0)
    location.select_option("")
    expect(tiles).to_have_text(["Simulated 24"])
    print("Simulated 8/8/6 and final channel filter passed")
    page.get_by_role("link", name="Coverage", exact=True).click()
    page.get_by_text("More filters", exact=True).click()
    page.get_by_label("Filter by location").filter(visible=True).select_option("gate")
    summaries = page.locator("details.panel:visible > summary")
    expect(summaries).to_have_count(3)
    expect(summaries.locator(".coverage-camera-heading strong")).to_have_text(
        ["Simulated 0", "Simulated 12", "Simulated 24"]
    )
    check_selection(page, api)
    browser.close()
