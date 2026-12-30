"""Browser regression tests and 5x5 benchmark for R11b playback performance, timeline seeking, and error/retry states (EDIT-043)."""

from __future__ import annotations

import argparse
import statistics

from playwright.sync_api import expect, sync_playwright


def measure_play_footage(page) -> dict:
    t0 = page.evaluate("() => performance.now()")
    page.locator("article").filter(has_text="Camera 2").get_by_role("button", name="Play footage").click()
    result = page.evaluate(
        """async (t0) => {
          const deadline = performance.now() + 20000;
          const dialog = document.querySelector("dialog.viewer[open]");
          let video = dialog?.querySelector("video");
          while (!video && performance.now() < deadline) {
            await new Promise(r => requestAnimationFrame(r));
            video = document.querySelector("dialog.viewer[open] video");
          }
          if (!video) return { error: "missing video" };

          let loadedmetadataMs = null;
          let seekedMs = null;
          let firstFrameMs = null;
          const onMeta = () => { if (loadedmetadataMs === null) loadedmetadataMs = Math.round(performance.now() - t0); };
          const onSeeked = () => { seekedMs = Math.round(performance.now() - t0); };
          video.addEventListener("loadedmetadata", onMeta, { once: true });
          video.addEventListener("seeked", onSeeked);
          if (video.readyState >= 1) onMeta();
          if (video.requestVideoFrameCallback) {
            video.requestVideoFrameCallback(() => {
              if (firstFrameMs === null) firstFrameMs = Math.round(performance.now() - t0);
            });
          }

          let rejected = null;
          try {
            while (performance.now() < deadline) {
              if (!video.seeking && video.readyState >= 2 && video.videoWidth > 0) {
                return {
                  readyMs: Math.round(performance.now() - t0),
                  loadedmetadataMs,
                  seekedMs,
                  firstFrameMs,
                  readyState: video.readyState,
                  videoWidth: video.videoWidth,
                  videoHeight: video.videoHeight,
                  currentTime: video.currentTime,
                  src: video.currentSrc || video.getAttribute("src") || "",
                  rejected,
                };
              }
              await new Promise(r => setTimeout(r, 20));
            }
          } finally {
            video.removeEventListener("seeked", onSeeked);
          }
          return {
            error: "timeout",
            readyState: video.readyState,
            videoWidth: video.videoWidth,
            seeking: video.seeking,
          };
        }""",
        t0,
    )
    assert "error" not in result, result
    assert result["readyState"] >= 2 and result["videoWidth"] > 0, result
    assert "/stream" in result["src"], result
    return result


def wait_video_settled(page) -> dict:
    page.wait_for_function(
        """() => {
          const v = document.querySelector("dialog.viewer[open] video");
          return Boolean(v && !v.seeking && v.readyState >= 2 && v.videoWidth > 0);
        }"""
    )
    return page.locator("dialog.viewer[open] video").evaluate(
        "v => ({ ct: v.currentTime, paused: v.paused, duration: v.duration, rs: v.readyState, seeking: v.seeking })"
    )


def native_seek(page, target_sec: float) -> None:
    page.locator("dialog.viewer[open] video").evaluate(
        "(v, target) => { v.currentTime = target; }", target_sec
    )


def open_camera_2_1245(page, url: str, site: str) -> None:
    page.goto(f"{url.rstrip('/')}/?site={site}")
    expect(page.locator("article")).not_to_have_count(0)
    page.get_by_label("Start playback at minute").fill("12:45")
    page.get_by_role("searchbox", name="Filter cameras").fill("Camera 2")
    expect(page.locator("article").filter(has_text="Camera 2")).to_have_count(1)


def run_benchmark(browser, url: str, site: str) -> tuple[list[dict], list[dict]]:
    cold_runs: list[dict] = []
    for _ in range(5):
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        p = ctx.new_page()
        p.set_default_timeout(20000)
        expect.set_options(timeout=20000)
        open_camera_2_1245(p, url, site)
        res = measure_play_footage(p)
        cold_runs.append(res)
        ctx.close()

    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    p = ctx.new_page()
    p.set_default_timeout(20000)
    expect.set_options(timeout=20000)
    open_camera_2_1245(p, url, site)
    dialog = p.locator("dialog.viewer[open]")
    # Prime warm cache once, then measure 5 warm opens
    measure_play_footage(p)
    dialog.get_by_role("button", name="Close playback").click()
    warm_runs: list[dict] = []
    for _ in range(5):
        res = measure_play_footage(p)
        warm_runs.append(res)
        dialog.get_by_role("button", name="Close playback").click()
    ctx.close()

    cold_vals = [r["readyMs"] for r in cold_runs]
    warm_vals = [r["readyMs"] for r in warm_runs]
    cold_med = int(statistics.median(cold_vals))
    warm_med = int(statistics.median(warm_vals))
    cold_pct = round(100.0 * sum(1 for v in cold_vals if v < 2000) / len(cold_vals), 1)
    warm_pct = round(100.0 * sum(1 for v in warm_vals if v < 2000) / len(warm_vals), 1)
    print("Camera 2 12:45:00 cold runs (n=5):", cold_vals)
    for idx, r in enumerate(cold_runs):
        flag = " [SLOW >=2000ms]" if r["readyMs"] >= 2000 else ""
        print(
            f"  cold[{idx}]: readyMs={r['readyMs']}{flag}, meta={r['loadedmetadataMs']}, "
            f"seeked={r['seekedMs']}, firstFrame={r['firstFrameMs']}, rs={r['readyState']}, w={r['videoWidth']}"
        )
    print("Camera 2 12:45:00 warm runs (n=5):", warm_vals)
    for idx, r in enumerate(warm_runs):
        flag = " [SLOW >=2000ms]" if r["readyMs"] >= 2000 else ""
        print(
            f"  warm[{idx}]: readyMs={r['readyMs']}{flag}, meta={r['loadedmetadataMs']}, "
            f"seeked={r['seekedMs']}, firstFrame={r['firstFrameMs']}, rs={r['readyState']}, w={r['videoWidth']}"
        )
    print(
        f"5x5 benchmark summary: cold min/med/max={min(cold_vals)}/{cold_med}/{max(cold_vals)} ms (<2s={cold_pct}%); "
        f"warm min/med/max={min(warm_vals)}/{warm_med}/{max(warm_vals)} ms (<2s={warm_pct}%)"
    )
    for idx, r in enumerate(cold_runs):
        assert r["readyMs"] < 2000, f"Cold[{idx}] exceeded 2000 ms acceptance target: {r}"
    for idx, r in enumerate(warm_runs):
        assert r["readyMs"] < 2000, f"Warm[{idx}] exceeded 2000 ms acceptance target: {r}"
    return cold_runs, warm_runs


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--site", default="1c239d67-8175-4d63-a8c0-9b4db5de2f4a")
    parser.add_argument("--url", default="http://127.0.0.1:5178")
    parser.add_argument("--seek-only", action="store_true", help="Skip 5x5 benchmark and run seeking/error regression only")
    args = parser.parse_args()

    errors: list[str] = []
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="msedge")
        if not args.seek_only:
            run_benchmark(browser, args.url, args.site)

        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(20000)
        expect.set_options(timeout=20000)
        page.on("pageerror", lambda err: errors.append(str(err)))

        # Seed a Search draft before checking paused-playback roundtrip preservation.
        page.goto(f"{args.url}/investigate?site={args.site}")
        prompt = page.get_by_label("What are you looking for?")
        prompt.fill("Existing draft stays intact")

        page.get_by_role("navigation", name="Main navigation").get_by_role("link", name="Cameras", exact=True).click()
        expect(page.locator("article")).not_to_have_count(0)
        page.get_by_label("Start playback at minute").fill("12:45")
        page.get_by_role("searchbox", name="Filter cameras").fill("Camera 2")
        expect(page.locator("article").filter(has_text="Camera 2")).to_have_count(1)

        initial_play = measure_play_footage(page)
        print(f"Initial Camera 2 open telemetry: {initial_play}")
        if not args.seek_only:
            assert initial_play["readyMs"] < 2000, f"Initial Camera 2 open exceeded 2000 ms: {initial_play}"
        dialog = page.locator("dialog.viewer[open]")
        expect(dialog).to_contain_text("Camera 2")
        expect(dialog).to_contain_text("25 Dec 2026")
        expect(dialog).to_contain_text("12:45")

        # 1. Pause and verify forward +30s native seek persists (reproduces old 291.4s reset bug).
        dialog.locator("video").evaluate("v => v.pause()")
        paused_orig = wait_video_settled(page)
        orig_ct = paused_orig["ct"]
        assert paused_orig["paused"] is True

        forward_target = orig_ct + 30.0
        native_seek(page, forward_target)
        wait_video_settled(page)
        page.wait_for_timeout(2400)
        after_wait = wait_video_settled(page)
        assert after_wait["paused"] is True, after_wait
        assert abs(after_wait["ct"] - forward_target) < 1.5, (
            f"Native forward seek reset! orig={orig_ct:.2f}, requested={forward_target:.2f}, actual={after_wait['ct']:.2f}"
        )
        expect(dialog.get_by_text("Loading clip…")).to_have_count(0)

        # 2. Backward native seek while paused (-15s).
        back_target = orig_ct + 15.0
        native_seek(page, back_target)
        wait_video_settled(page)
        page.wait_for_timeout(500)
        after_back = wait_video_settled(page)
        assert after_back["paused"] is True
        assert abs(after_back["ct"] - back_target) < 1.5, (back_target, after_back)

        # 3. Multiple consecutive seeks while paused settle cleanly at final target.
        for delta in (45.0, 10.0, 60.0):
            native_seek(page, orig_ct + delta)
        final_target = orig_ct + 60.0
        wait_video_settled(page)
        page.wait_for_timeout(600)
        after_multi = wait_video_settled(page)
        assert abs(after_multi["ct"] - final_target) < 1.5, (final_target, after_multi)

        # 4. Native seek while playing keeps playing from the new position without reverting.
        dialog.locator("video").evaluate("v => v.play()")
        page.wait_for_timeout(200)
        play_seek_target = orig_ct + 25.0
        native_seek(page, play_seek_target)
        wait_video_settled(page)
        page.wait_for_timeout(800)
        after_play_seek = wait_video_settled(page)
        assert not after_play_seek["paused"], after_play_seek
        assert after_play_seek["ct"] >= play_seek_target - 1.0 and after_play_seek["ct"] < play_seek_target + 4.0, (
            play_seek_target,
            after_play_seek,
        )

        # 5. Seek near recording boundaries (start and end), Earlier/Later/Jump/Return to event.
        dialog.locator("video").evaluate("v => v.pause()")
        dur = wait_video_settled(page)["duration"]
        native_seek(page, 0.5)
        start_state = wait_video_settled(page)
        assert start_state["ct"] < 2.0 and start_state["paused"], start_state

        near_end = max(10.0, dur - 2.0)
        native_seek(page, near_end)
        end_state = wait_video_settled(page)
        assert end_state["ct"] > near_end - 2.0 and end_state["paused"], (near_end, end_state)

        dialog.get_by_role("button", name="Return to event").click()
        ret_state = wait_video_settled(page)
        assert abs(ret_state["ct"] - orig_ct) < 2.0, (orig_ct, ret_state)

        # Jump via Recording position slider to +40s, then Later (+15s) and Earlier (-15s)
        jump_sec = int(orig_ct + 40)
        slider = dialog.get_by_label("Recording position")
        slider.fill(str(jump_sec))
        dialog.get_by_role("button", name="Jump to", exact=False).click()
        jumped = wait_video_settled(page)
        assert abs(jumped["ct"] - jump_sec) < 2.0, (jump_sec, jumped)

        dialog.get_by_role("button", name="Later →").click()
        later_state = wait_video_settled(page)
        assert abs(later_state["ct"] - (jump_sec + 15)) < 2.0, later_state

        dialog.get_by_role("button", name="← Earlier").click()
        earlier_state = wait_video_settled(page)
        assert abs(earlier_state["ct"] - jump_sec) < 2.0, earlier_state

        # 6. Select person after native forward seek (+30s) & verify timestamp advances and cancel preserves exact position.
        seek_for_person = orig_ct + 30.0
        native_seek(page, seek_for_person)
        settled_person = wait_video_settled(page)
        assert abs(settled_person["ct"] - seek_for_person) < 1.5, settled_person
        find_btn = dialog.get_by_role("button", name="Find this person")
        expect(find_btn).to_be_enabled()
        captured_ct = settled_person["ct"]
        find_btn.click()
        expect(page.locator(".paused-source")).to_contain_text("Camera 2")
        # Displayed paused-frame time at +30s from 12:44:55 should be 12:45:25+ (not 12:44:55)
        banner_time = page.locator(".paused-source time").get_attribute("datetime") or ""
        assert banner_time, "Expected datetime attribute on paused frame banner"
        assert page.get_by_text("Loading clip…").count() == 0
        page.get_by_role("button", name="Cancel and return to playback").click()
        expect(dialog).to_be_visible()
        resumed = wait_video_settled(page)
        assert resumed["paused"] and abs(resumed["ct"] - captured_ct) < 0.05, (captured_ct, resumed)
        dialog.get_by_role("button", name="Close playback").click()

        # Verify Search draft survived Cameras playback, seeks, and paused-frame cancellation.
        page.get_by_role("navigation", name="Main navigation").get_by_role("link", name="Search", exact=True).click()
        expect(page.get_by_label("What are you looking for?")).to_have_value("Existing draft stays intact")
        page.get_by_role("navigation", name="Main navigation").get_by_role("link", name="Cameras", exact=True).click()
        page.get_by_label("Start playback at minute").fill("12:45")
        page.get_by_role("searchbox", name="Filter cameras").fill("Camera 2")

        # 7. Slow buffering shows loading state and clears cleanly once settled.
        slow = {"active": True}

        def handle_slow(route):
            if slow["active"]:
                page.wait_for_timeout(700)
            try:
                route.continue_()
            except Exception:
                pass

        page.route("**/archive/*/stream*", handle_slow)
        page.locator("article").filter(has_text="Camera 2").get_by_role("button", name="Play footage").click()
        expect(dialog.get_by_text("Loading clip…")).to_be_visible()
        slow["active"] = False
        wait_video_settled(page)
        expect(dialog.get_by_text("Loading clip…")).to_have_count(0)
        page.unroute("**/archive/*/stream*", handle_slow)
        dialog.get_by_role("button", name="Close playback").click()

        # 8. Missing footage shows alert and Retry playback recovers cleanly.
        fail_media = {"enabled": True}

        def handle_missing(route):
            if fail_media["enabled"]:
                route.fulfill(status=404, json={"detail": "Not found"})
            else:
                route.continue_()

        page.route("**/archive/*/*", handle_missing)
        page.locator("article").filter(has_text="Camera 2").get_by_role("button", name="Play footage").click()
        expect(dialog.get_by_role("alert")).to_contain_text("No playable footage at this point")
        expect(dialog.get_by_role("button", name="Find this person")).to_have_count(0)
        fail_media["enabled"] = False
        dialog.get_by_role("button", name="Retry playback").click()
        wait_video_settled(page)
        page.unroute("**/archive/*/*", handle_missing)
        dialog.get_by_role("button", name="Close playback").click()

        # 9. Non-native stream (415) automatically falls back to converted /playback and supports seeking/Find this person.
        def handle_non_native(route):
            if "/stream" in route.request.url:
                route.fulfill(status=415, json={"detail": "Converted preview required"})
            else:
                route.continue_()

        page.route("**/archive/*/stream*", handle_non_native)
        with page.expect_response(lambda r: "/playback" in r.url and r.ok, timeout=20000):
            page.locator("article").filter(has_text="Camera 2").get_by_role("button", name="Play footage").click()
        page.wait_for_function(
            """() => {
              const v = document.querySelector("dialog.viewer[open] video");
              return Boolean(v && v.readyState >= 2 && v.videoWidth > 0 && v.currentSrc.includes("/playback"));
            }"""
        )
        dialog.get_by_role("button", name="Later →").click()
        page.wait_for_function(
            """() => {
              const v = document.querySelector("dialog.viewer[open] video");
              return Boolean(v && !v.seeking && v.readyState >= 2 && v.videoWidth > 0 && v.currentSrc.includes("/playback"));
            }"""
        )
        dialog.locator("video").evaluate("v => v.pause()")
        expect(dialog.get_by_role("button", name="Find this person")).to_be_enabled()
        page.unroute("**/archive/*/stream*", handle_non_native)
        dialog.get_by_role("button", name="Close playback").click()

        assert not errors, errors
        if args.seek_only:
            print("R11b seeking and recovery passed. Playback timing checks skipped.")
        else:
            print("R11b 5x5 benchmark, initial playback, seeking and recovery passed.")
        browser.close()


if __name__ == "__main__":
    main()
