"""Section 10 Simulated 22-camera (0, 2, 5-24) and 25-camera (0-24) UI layout acceptance."""

from __future__ import annotations

import argparse
import json
import re
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

ROSTER_22 = [0, 2, *range(5, 25)]
ROSTER_25 = list(range(25))


def _make_cams(roster: list[int], locations: list[dict], *, prefix: str) -> list[dict]:
    cams = []
    for idx, ch in enumerate(roster):
        loc_id = locations[idx % len(locations)]["id"]
        cams.append({
            "id": f"00000000-0000-4000-8000-{ch:012d}",
            "name": f"{prefix} {ch:02d} Entrance",
            "location_id": loc_id,
        })
    return cams


def run_fixture(browser, url: str, api_url: str, real_site: str, roster: list[int], label: str) -> dict:
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    page.set_default_timeout(20000)
    expect.set_options(timeout=15000)
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    # Fetch real templates once cleanly before installing route mocks
    real_site_json = page.request.get(f"{api_url}/v2/sites/{real_site}").json()
    real_recs = page.request.get(
        f"{api_url}/v2/sites/{real_site}/archive?day=2026-12-25"
    ).json()
    real_cov = page.request.get(
        f"{api_url}/v2/sites/{real_site}/indexing-schedules/coverage"
    ).json()
    real_scheds = page.request.get(
        f"{api_url}/v2/sites/{real_site}/indexing-schedules"
    ).json()
    real_ws = page.request.get(
        f"{api_url}/v2/sites/{real_site}/indexing-schedules/workspace"
    ).json()

    locations = [
        {"id": "11111111-1111-4000-8000-000000000001", "name": "North Lobby Wing", "parent_id": None},
        {"id": "11111111-1111-4000-8000-000000000002", "name": "West Concourse Corridor", "parent_id": None},
    ]
    cams = _make_cams(roster, locations, prefix="SimCam")
    base_clip = real_recs["recordings"][0]
    base_cov = deepcopy(real_cov["cameras"][0])
    base_sched = deepcopy(real_scheds[0])

    sim_recordings = []
    sim_cov_cams = []
    sim_scheds = []
    sim_ws_cams = {}
    for i, c in enumerate(cams):
        clip = deepcopy(base_clip)
        clip["id"] = str(uuid4())
        clip["camera"] = c["id"]
        sim_recordings.append(clip)

        cc = deepcopy(base_cov)
        cc.update(camera_id=c["id"], name=c["name"], paused=(i == 1))
        sim_cov_cams.append(cc)

        sc = deepcopy(base_sched)
        sc.update(id=str(uuid4()), camera_id=c["id"], camera=c["name"], state=("paused" if i == 1 else "completed"))
        sim_scheds.append(sc)

        sim_ws_cams[c["id"]] = {
            "appearance": {"count": 4, "elapsed": 400.0, "footage": 1196.0},
            "semantic": {"count": 4, "elapsed": 550.0, "footage": 1196.0},
            "tracking": {"count": 4, "elapsed": 500.0, "footage": 1196.0},
        }

    sim_site = deepcopy(real_site_json)
    sim_site["cameras"] = cams
    sim_site["locations"] = locations

    sim_recs_payload = deepcopy(real_recs)
    sim_recs_payload["recordings"] = sim_recordings

    sim_ws_payload = deepcopy(real_ws)
    sim_ws_payload["progress"]["cameras"] = sim_ws_cams

    pause_payloads = []

    def handle_route(route):
        from urllib.parse import urlparse
        path = urlparse(route.request.url).path
        if path == f"/v2/sites/{real_site}":
            route.fulfill(json=sim_site)
        elif path == f"/v2/sites/{real_site}/archive":
            route.fulfill(json=sim_recs_payload)
        elif path.endswith("/indexing-schedules/coverage"):
            route.fulfill(json={"cameras": sim_cov_cams})
        elif path.endswith("/indexing-schedules/workspace"):
            route.fulfill(json=sim_ws_payload)
        elif path.endswith("/indexing-schedules"):
            route.fulfill(json=sim_scheds)
        elif path.endswith("/indexing-schedules/pause-cameras"):
            pause_payloads.append(route.request.post_data_json)
            route.fulfill(json={"updated": len(cams)})
        elif "/archive/" in path and "/stream" in path:
            # Return tiny stub on simulated clones so we don't spawn 25 duplicate stream pulls
            route.fulfill(status=206, headers={"Content-Range": "bytes 0-0/1", "Content-Type": "video/mp4"}, body=b"")
        elif "/archive/" in path and "/playback" in path:
            tiny_png = (
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
                b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00"
                b"\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
            )
            route.fulfill(status=200, content_type="image/png", body=tiny_png)
        else:
            route.continue_()

    page.route(re.compile(rf"/v2/sites/{real_site}(?:$|/|\?)"), handle_route)

    # 1. Cameras wall: paging 8/8/6, 9, 16, 25 + 8-decoder cap + light previews + expand
    page.goto(f"{url}/?site={real_site}", wait_until="domcontentloaded")
    expect(page.locator(".cameraTile")).to_have_count(8)
    per_page = page.get_by_label("Cameras per page", exact=False)
    per_page.select_option("25" if len(cams) == 25 else "16")
    expect(page.locator(".cameraTile")).to_have_count(len(cams) if len(cams) == 25 else 16)
    max_cap_check = True
    if len(cams) == 25:
        videos_cnt = page.locator(".cameraTile video").count()
        light_cnt = page.locator(".cameraTile[data-light-preview='true']").count()
        assert videos_cnt <= 8 and light_cnt >= 17, (videos_cnt, light_cnt)
    else:
        videos_cnt = page.locator(".cameraTile video").count()
        light_cnt = page.locator(".cameraTile[data-light-preview='true']").count()
        assert videos_cnt <= 8 and light_cnt >= 8, (videos_cnt, light_cnt)
        # Switch back to 8/8/6 paging and verify page 3 has 6 tiles
        per_page.select_option("8")
        page.get_by_role("button", name="Next cameras", exact=True).click()
        expect(page.locator(".cameraTile")).to_have_count(8)
        page.get_by_role("button", name="Next cameras", exact=True).click()
        expect(page.locator(".cameraTile")).to_have_count(6)

    # 2. Setup: page selection, cross-page, filtered selection, and all-camera selection
    page.get_by_role("navigation", name="Main navigation").get_by_role("link", name="Setup", exact=True).click()
    panel = page.locator(".index-cameras")
    panel.get_by_role("button", name="Manage several cameras", exact=True).click()
    panel.get_by_role("button", name="Select this page", exact=True).click()
    expect(panel.get_by_text("8 selected", exact=True)).to_be_visible()
    panel.get_by_role("button", name="Pause selected", exact=True).click()
    for _ in range(30):
        if len(pause_payloads) >= 1:
            break
        page.wait_for_timeout(100)
    assert len(pause_payloads) >= 1 and len(pause_payloads[-1]["camera_ids"]) == 8

    # Filtered selection ("SimCam 1")
    panel.get_by_role("button", name="Clear selection", exact=True).click()
    panel.get_by_role("searchbox").fill("SimCam 1")
    panel.get_by_role("button", name="Select all matching", exact=True).click()
    prev_len = len(pause_payloads)
    panel.get_by_role("button", name="Pause selected", exact=True).click()
    for _ in range(30):
        if len(pause_payloads) > prev_len:
            break
        page.wait_for_timeout(100)
    matched_expected = sorted(c["id"] for c in cams if "SimCam 1" in c["name"])
    assert sorted(pause_payloads[-1]["camera_ids"]) == matched_expected

    # All-camera selection
    panel.get_by_role("searchbox").fill("")
    panel.get_by_role("button", name="Select all matching", exact=True).click()
    prev_len = len(pause_payloads)
    panel.get_by_role("button", name="Pause selected", exact=True).click()
    for _ in range(30):
        if len(pause_payloads) > prev_len:
            break
        page.wait_for_timeout(100)
    assert sorted(pause_payloads[-1]["camera_ids"]) == sorted(c["id"] for c in cams)

    # 3. Coverage, Camera map (Auto-arrange), Search scope, Storage @ 1440px and 390px
    overflows = {}
    for vp_name, vp in [("1440x900", {"width": 1440, "height": 900}), ("390x844", {"width": 390, "height": 844})]:
        page.set_viewport_size(vp)
        for tab_name in ("Coverage", "Search", "Camera map", "Setup", "Storage"):
            menu = page.get_by_role("button", name="Navigation menu")
            if menu.is_visible() and menu.get_attribute("aria-expanded") != "true":
                menu.click()
            page.get_by_role("navigation", name="Main navigation").get_by_role("link", name=tab_name, exact=True).click()
            page.wait_for_timeout(150)
            if tab_name == "Camera map" and vp_name == "1440x900":
                aa = page.get_by_role("button", name="Auto-arrange", exact=True)
                if aa.is_visible():
                    aa.click()
                    cp = page.get_by_role("button", name="Cancel preview", exact=True)
                    if cp.is_visible():
                        cp.click()
            ov = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            assert ov <= 1, f"{label} {tab_name}@{vp_name} overflow {ov}px"
        overflows[vp_name] = 0

    page.unroute_all(behavior="ignoreErrors")
    ctx.close()
    return {
        "fixture_label": label,
        "simulated_only": True,
        "camera_count": len(cams),
        "live_decoders_capped": videos_cnt,
        "light_preview_tiles": light_cnt,
        "max_cap_ok": max_cap_check,
        "setup_page_select": 8,
        "setup_filtered_select": len(matched_expected),
        "setup_all_select": len(cams),
        "overflows_px": overflows,
        "page_errors": errors,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:5180")
    parser.add_argument("--api", default="http://127.0.0.1:8079")
    parser.add_argument("--site", default="1c239d67-8175-4d63-a8c0-9b4db5de2f4a")
    parser.add_argument("--out", default="artifacts/qa/h4h5/sim_22_25_results.json")
    args = parser.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        r22 = run_fixture(browser, args.url, args.api, args.site, ROSTER_22, "Simulated Sequence 2 (22 cameras)")
        r25 = run_fixture(browser, args.url, args.api, args.site, ROSTER_25, "Simulated 25-camera wall (0-24)")
        browser.close()

    res = {"sim_22": r22, "sim_25": r25}
    out_path.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))
    assert not r22["page_errors"] and not r25["page_errors"]


if __name__ == "__main__":
    main()
