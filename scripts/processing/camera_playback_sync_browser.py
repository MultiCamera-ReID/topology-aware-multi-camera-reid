"""H4/H5 acceptance check for Section 5A (Cameras grid, 8-camera sync @ 120s, controls, error recovery, and Find this person handoff)."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def measure_wall_initial_and_playback(browser, url: str, site: str, *, is_cold: bool) -> dict:
    # 1440x1600 places all 8 tiles inside the IntersectionObserver viewport so all 8 decoders run concurrently
    ctx = browser.new_context(viewport={"width": 1440, "height": 1600})
    page = ctx.new_page()
    page.set_default_timeout(60000)
    errors: list[str] = []
    page.on("pageerror", lambda err: errors.append(str(err)))

    t_nav = time.monotonic()
    page.goto(f"{url}/?site={site}", wait_until="domcontentloaded")
    tiles = page.locator(".cameraTile")
    expect(tiles).to_have_count(8, timeout=20000)

    # Initial load: measure time to first 6/8 ready (HTTP/1.1 pool) and all 8/8 ready
    six_ready_ms = None
    all_ready_ms = None
    play_start_ms = None
    deadline = time.monotonic() + 75.0
    while time.monotonic() < deadline:
        st = page.evaluate(
            """() => Array.from(document.querySelectorAll('.cameraTile video')).map((v, i) => ({
                i, rs: v.readyState, w: v.videoWidth, paused: v.paused, ct: v.currentTime
            }))"""
        )
        now_ms = round((time.monotonic() - t_nav) * 1000, 1)
        ready_cnt = sum(1 for x in st if x["rs"] >= 2 and x["w"] > 0)
        playing_cnt = sum(1 for x in st if x["rs"] >= 2 and not x["paused"] and x["ct"] > 0.05)
        if six_ready_ms is None and ready_cnt >= 6:
            six_ready_ms = now_ms
        if all_ready_ms is None and ready_cnt == 8:
            all_ready_ms = now_ms
        if play_start_ms is None and playing_cnt >= 6 and ready_cnt == 8:
            play_start_ms = now_ms
        if all_ready_ms is not None and play_start_ms is not None:
            break
        page.wait_for_timeout(200)
    initial_load_ms = all_ready_ms or round((time.monotonic() - t_nav) * 1000, 1)
    if play_start_ms is None:
        play_start_ms = round((time.monotonic() - t_nav) * 1000, 1)

    page.get_by_role("button", name="Pause all", exact=True).click()
    page.wait_for_function(
        "() => Array.from(document.querySelectorAll('.cameraTile video')).every(v => v.paused)",
        timeout=10000,
    )

    slider = page.get_by_label("Archive position", exact=True)
    t_seek = time.monotonic()
    slider.fill("1200")

    samples = []
    seek_complete_ms = None
    settled_ms = None
    deadline = time.monotonic() + 35.0
    while time.monotonic() < deadline:
        elapsed_ms = round((time.monotonic() - t_seek) * 1000, 1)
        snap = page.evaluate(
            """() => {
                const vids = Array.from(document.querySelectorAll('.cameraTile video'));
                const times = vids.map(v => v.currentTime);
                const seeking = vids.filter(v => v.seeking).length;
                const ready = vids.filter(v => v.readyState >= 2).length;
                const maxCt = times.length ? Math.max(...times) : 0;
                const minCt = times.length ? Math.min(...times) : 0;
                const maxTargetErr = times.length ? Math.max(...times.map(t => Math.abs(t - 120.0))) : 999;
                return {
                    count: vids.length,
                    seeking,
                    ready,
                    times: times.map(t => Number(t.toFixed(3))),
                    spread: Number((maxCt - minCt).toFixed(4)),
                    maxTargetErr: Number(maxTargetErr.toFixed(4)),
                };
            }"""
        )
        if snap["count"] == 8 and snap["seeking"] == 0 and snap["ready"] == 8:
            if seek_complete_ms is None:
                seek_complete_ms = elapsed_ms
            if snap["maxTargetErr"] <= 0.15 and snap["spread"] <= 0.15:
                settled_ms = elapsed_ms
                samples.append({"ms": elapsed_ms, **snap})
                break
        if len(samples) < 12 or elapsed_ms % 1000 < 260:
            samples.append({"ms": elapsed_ms, **snap})
        page.wait_for_timeout(200)

    final_snap = samples[-1] if samples else {}
    ctx.close()
    return {
        "kind": "cold" if is_cold else "warm",
        "six_ready_ms": six_ready_ms,
        "initial_load_ms": initial_load_ms,
        "play_start_ms": play_start_ms,
        "seek_complete_ms": seek_complete_ms,
        "settled_ms": settled_ms,
        "settled_spread_s": final_snap.get("spread"),
        "settled_max_target_err_s": final_snap.get("maxTargetErr"),
        "final_times_s": final_snap.get("times", []),
        "page_errors": errors,
    }


def check_controls_and_handoff(browser, url: str, site: str) -> dict:
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    page.set_default_timeout(30000)
    expect.set_options(timeout=20000)
    errors: list[str] = []
    page.on("pageerror", lambda err: errors.append(str(err)))

    page.goto(f"{url}/?site={site}", wait_until="domcontentloaded")
    expect(page.locator(".cameraTile")).to_have_count(8)
    page.wait_for_function(
        "() => Array.from(document.querySelectorAll('.cameraTile video')).filter(v => !v.paused && v.readyState >= 2).length >= 2",
        timeout=60000,
    )
    viewport_suspension = page.evaluate(
        """() => {
            const vids = Array.from(document.querySelectorAll('.cameraTile video'));
            return {
                total: vids.length,
                playing_in_view: vids.filter(v => !v.paused).length,
                paused_below_fold: vids.filter(v => v.paused).length,
            };
        }"""
    )

    body = page.locator(".wallContainer").inner_text()
    for i in range(8):
        assert f"Camera {i}" in body, f"Missing Camera {i}"
    assert "Staircase" in body, "Missing Staircase location on Camera 0"

    # Location filter (Staircase -> 1 camera) then clear -> 8
    page.get_by_label("Filter by location", exact=False).or_(
        page.locator(".arc select").filter(has_text="Staircase")
    ).first.select_option(label="Staircase")
    expect(page.locator(".cameraTile")).to_have_count(1)
    page.get_by_label("Filter by location", exact=False).or_(
        page.locator(".arc select").filter(has_text="All locations")
    ).first.select_option(label="All locations")
    expect(page.locator(".cameraTile")).to_have_count(8)

    # Speed selector 0.5x, 1.5x, 2x, 1x
    speed_select = page.get_by_label("Playback speed", exact=True)
    for sp in ("0.5", "1.5", "2", "1"):
        speed_select.select_option(sp)
        page.wait_for_function(
            f"() => Array.from(document.querySelectorAll('.cameraTile video')).some(v => v.playbackRate === {sp})"
        )

    # Paging 4 per page -> Next cameras -> 8 per page
    per_page = page.get_by_label("Cameras per page", exact=False)
    per_page.select_option("4")
    expect(page.locator(".cameraTile")).to_have_count(4)
    page.get_by_role("button", name="Next cameras", exact=True).click()
    expect(page.locator(".cameraTile")).to_contain_text(["Camera 4"])
    per_page.select_option("8")
    expect(page.locator(".cameraTile")).to_have_count(8)

    # Pause / Restart / Play all
    page.get_by_role("button", name="Pause all", exact=True).click()
    page.get_by_role("button", name="Restart", exact=True).click()
    expect(page.locator(".wallClock")).to_have_text("12:40:04")
    page.get_by_role("button", name="Play all", exact=True).click()
    page.wait_for_timeout(1200)
    assert page.locator(".wallClock").inner_text() != "12:40:04"

    # Fullscreen button clickable without uncaught errors
    fs_btn = page.get_by_role("button", name="Enter wall fullscreen", exact=True)
    expect(fs_btn).to_be_visible()

    # Expand Camera 0 -> Back to grid
    page.get_by_role("button", name="Expand Camera 0", exact=True).click()
    expect(page.get_by_role("button", name="Back to grid", exact=True)).to_be_visible()
    page.get_by_role("button", name="Back to grid", exact=True).click()
    expect(page.locator(".cameraTile")).to_have_count(8)

    # Prefill Search draft, return to Cameras, seek 120s paused, Find this person -> Cancel
    page.get_by_role("navigation", name="Main navigation").get_by_role("link", name="Search", exact=True).click()
    prompt = page.get_by_role("textbox", name="What are you looking for?")
    prompt.fill("Existing operator draft")
    page.get_by_role("navigation", name="Main navigation").get_by_role("link", name="Cameras", exact=True).click()
    page.get_by_role("button", name="Pause all", exact=True).click()
    # Repeated pauses without seeking must enable capture on a settled frame.
    first_tile = page.locator(".cameraTile").first
    for _ in range(6):
        page.get_by_role("button", name="Play all", exact=True).click()
        page.wait_for_function(
            "() => { const v = document.querySelector('.cameraTile video'); "
            "return v && !v.paused && !v.seeking && v.readyState >= 2; }"
        )
        page.get_by_role("button", name="Pause all", exact=True).click()
        expect(first_tile.get_by_role("button", name="Find this person", exact=True)).to_be_enabled()
    page.get_by_label("Archive position", exact=True).fill("1200")
    page.wait_for_function(
        "() => { const v = document.querySelectorAll('.cameraTile video')[0]; return v && !v.seeking && v.readyState >= 2 && Math.abs(v.currentTime - 120) < 0.2; }",
        timeout=25000,
    )
    paused_clock = page.locator(".wallClock").inner_text()

    find_btn = page.locator(".cameraTile").first.get_by_role("button", name="Find this person", exact=True)
    expect(find_btn).to_be_enabled(timeout=15000)
    find_btn.click()
    ref_region = page.get_by_role("region", name="Playback reference")
    expect(ref_region.get_by_role("button", name="Cancel and return to playback", exact=True)).to_be_visible()
    expect(ref_region).to_contain_text("Camera 0")
    expect(ref_region).to_contain_text("12:42:04 PM")
    expect(page.get_by_role("group").get_by_role("button", name="Person 1", exact=False).or_(page.get_by_role("button", name="Use this person", exact=True)).first).to_be_visible(timeout=25000)
    ref_region.get_by_role("button", name="Cancel and return to playback", exact=True).click()
    expect(page.locator(".wallClock")).to_have_text(paused_clock)
    page.get_by_role("navigation", name="Main navigation").get_by_role("link", name="Search", exact=True).click()
    expect(prompt).to_have_value("Existing operator draft")

    # Play footage dialog 404 retry recovery
    page.get_by_role("navigation", name="Main navigation").get_by_role("link", name="Cameras", exact=True).click()
    fail_once = {"on": True}

    def route_stream_fail(route):
        if fail_once["on"] and "/stream" in route.request.url:
            route.fulfill(status=404, json={"detail": "Missing clip"})
        else:
            route.continue_()

    page.route("**/v2/sites/*/archive/*/stream*", route_stream_fail)
    page.route("**/v2/sites/*/archive/*/playback*", lambda r: r.fulfill(status=404, json={"detail": "Missing clip"}))
    page.locator(".cameraTile").nth(2).get_by_role("button", name="Play footage", exact=True).click()
    dlg = page.locator("dialog.viewer[open]")
    expect(dlg).to_be_visible()
    retry = dlg.get_by_role("button", name="Retry playback", exact=True)
    expect(retry).to_be_visible(timeout=15000)
    fail_once["on"] = False
    page.unroute("**/v2/sites/*/archive/*/playback*")
    retry.click()
    page.wait_for_function(
        "() => { const v = document.querySelector('dialog.viewer[open] video'); return v && v.readyState >= 2 && v.videoWidth > 0; }",
        timeout=25000,
    )
    dlg.get_by_role("button", name="Close playback", exact=True).click()
    page.unroute_all(behavior="ignoreErrors")
    ctx.close()
    return {
        "controls_and_handoff_ok": True,
        "viewport_1440x900_suspension": viewport_suspension,
        "paused_clock_preserved": paused_clock,
        "page_errors": errors,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:5180")
    parser.add_argument("--site", default="1c239d67-8175-4d63-a8c0-9b4db5de2f4a")
    parser.add_argument("--out", default="artifacts/qa/h4h5/wall_sync_results.json")
    parser.add_argument("--controls-only", action="store_true")
    args = parser.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    report = json.loads(out_path.read_text(encoding="utf-8")) if args.controls_only and out_path.exists() else {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        if not args.controls_only:
            cold = measure_wall_initial_and_playback(browser, args.url, args.site, is_cold=True)
            report["cold_8cam"] = cold
            out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
            print("COLD:", json.dumps(cold), flush=True)
            time.sleep(1.5)

            warm = measure_wall_initial_and_playback(browser, args.url, args.site, is_cold=False)
            report["warm_8cam"] = warm
            out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
            print("WARM:", json.dumps(warm), flush=True)
            time.sleep(1.5)

        controls = check_controls_and_handoff(browser, args.url, args.site)
        report["controls"] = controls
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        browser.close()

    print(json.dumps(report, indent=2))
    assert not report.get("cold_8cam", {}).get("page_errors")
    assert not report.get("warm_8cam", {}).get("page_errors")
    assert not controls["page_errors"]
    assert report.get("cold_8cam", {}).get("settled_ms") is not None
    assert report.get("warm_8cam", {}).get("settled_ms") is not None


if __name__ == "__main__":
    main()
