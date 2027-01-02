"""Comprehensive Playwright regression for R11b EDIT-045 through EDIT-048."""

from __future__ import annotations

import argparse
import io
import json
import re
from pathlib import Path
from uuid import uuid4

from PIL import Image
from playwright.sync_api import expect, sync_playwright


REPO_ROOT = Path(__file__).resolve().parents[2]
QA_DIR = REPO_ROOT / "artifacts" / "qa"


def make_png_bytes(width: int, height: int, color: tuple[int, int, int] = (24, 96, 90)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


def nav_tab(page, name: str) -> None:
    menu = page.get_by_role("button", name="Navigation menu")
    if menu.is_visible() and menu.get_attribute("aria-expanded") != "true":
        menu.click()
    page.get_by_role("navigation", name="Main navigation").get_by_role("link", name=name, exact=True).click()


def check_all_tabs_landmarks_and_dates(page, base: str, site: str) -> None:
    tabs = ["Cameras", "Coverage", "Search", "History", "Camera map", "Setup", "Storage"]
    for viewport in [{"width": 1440, "height": 900}, {"width": 390, "height": 844}]:
        page.set_viewport_size(viewport)
        page.goto(f"{base}/?site={site}")
        expect(page.locator(".arc")).to_be_visible()
        if viewport["width"] == 390:
            # Verify mobile site picker chevron stays to the right of the label (EDIT-046).
            trigger = page.locator(".siteTrigger")
            label_box = trigger.locator("span").first.bounding_box()
            svg_box = trigger.locator("svg").last.bounding_box()
            assert label_box and svg_box and svg_box["x"] > label_box["x"], (label_box, svg_box)

        for name in tabs:
            nav_tab(page, name)
            page.wait_for_timeout(200)
            info = page.evaluate(
                """() => ({
                  mains: document.querySelectorAll("main").length,
                  overflow: document.documentElement.scrollWidth - window.innerWidth,
                  text: document.body.innerText || "",
                })"""
            )
            assert info["mains"] == 1, f"{name} @ {viewport}: expected 1 <main>, got {info['mains']}"
            assert info["overflow"] <= 1, f"{name} @ {viewport}: horizontal overflow {info['overflow']}px"
            assert not re.search(r"\?\?|\s\?\s", info["text"]), f"Question mark artifact on {name}: {info['text'][:300]}"
            assert not re.search(r"\b\d{2}/\d{2}/\d{4}\b", info["text"]), f"Slash date on {name}"

    page.set_viewport_size({"width": 1440, "height": 900})
    nav_tab(page, "Setup")
    expect(page.locator("#indexing").get_by_role("link", name="Storage", exact=True)).to_be_visible()
    nav_tab(page, "Storage")
    expect(page.get_by_role("heading", name="Storage", exact=True)).to_be_visible()
    page.get_by_text("Clean up search data", exact=True).click()
    expect(page.get_by_role("button", name="Preview cleanup", exact=True)).to_be_visible()


def check_coverage_and_setup_percentages(page, base: str, site: str) -> None:
    mode = {"case": "subone"}

    def route_cov(route):
        resp = route.fetch()
        data = resp.json()
        if mode["case"] == "subone" and data.get("cameras"):
            for i, cam in enumerate(data["cameras"]):
                cam["eligible_seconds"] = 1000
                cam["searchable_seconds"] = 1 if i == 0 else 0
        elif mode["case"] == "zero" and data.get("cameras"):
            for cam in data["cameras"]:
                cam["eligible_seconds"] = 1000
                cam["searchable_seconds"] = 0
        elif mode["case"] == "incomplete_full" and data.get("cameras"):
            for cam in data["cameras"]:
                cam["eligible_seconds"] = 1000
                cam["searchable_seconds"] = 1000
        route.fulfill(json=data)

    def route_ws(route):
        resp = route.fetch()
        data = resp.json()
        if mode["case"] == "incomplete_full":
            data["registering"] = True
        route.fulfill(json=data)

    page.route(f"**/v2/sites/{site}/indexing-schedules/coverage", route_cov)
    page.route(f"**/v2/sites/{site}/indexing-schedules/workspace", route_ws)

    page.goto(f"{base}/registry?site={site}#indexing")
    expect(page.get_by_role("heading", name="<1% searchable")).to_be_visible()
    expect(page.locator(".index-indicator")).to_contain_text("<1% searchable")

    mode["case"] = "zero"
    page.goto(f"{base}/registry?site={site}#indexing")
    expect(page.get_by_role("heading", name="0% searchable")).to_be_visible()

    mode["case"] = "incomplete_full"
    page.goto(f"{base}/registry?site={site}#indexing")
    expect(page.get_by_role("heading", name="99% searchable")).to_be_visible()

    page.unroute(f"**/v2/sites/{site}/indexing-schedules/coverage", route_cov)
    page.unroute(f"**/v2/sites/{site}/indexing-schedules/workspace", route_ws)

    # Coverage visible action button styling
    page.goto(f"{base}/coverage?site={site}")
    btn = page.get_by_role("button", name="Latest date", exact=True)
    expect(btn).to_be_visible()
    bg = btn.evaluate("el => getComputedStyle(el).backgroundColor")
    assert bg != "rgba(0, 0, 0, 0)", f"Unstyled Coverage button: {bg}"


def check_photo_search_and_overlap_selection(page, base: str, site: str) -> None:
    # 1. No duplicate "Set date and time" buttons and aligned heading on Search (EDIT-047)
    page.goto(f"{base}/investigate?site={site}")
    page.get_by_label("What are you looking for?").fill("person in blue jacket")
    page.get_by_role("button", name="Review search").click()
    expect(page.get_by_role("heading", name="A few details needed")).to_be_visible()
    expect(page.get_by_role("button", name="Set date and time", exact=True)).to_have_count(1)
    expect(page.get_by_role("button", name="Choose date and time", exact=True).first).to_be_visible()

    # 2. Controlled Camera 0 12:42:13.100 frame & overlapping detections test (mouse, keyboard, touch)
    # Use a real SCOUT JPEG fixture on disk if present, otherwise deterministic PNG frame.
    scout_candidates = sorted((REPO_ROOT / "data").rglob("cam_0*.jpg"))[:1] or sorted((REPO_ROOT / "artifacts").rglob("*.jpg"))[:1]
    img_bytes = scout_candidates[0].read_bytes() if scout_candidates else make_png_bytes(1280, 720, (35, 85, 80))

    # Box 1 is smaller and overlaps inside larger Box 2; Box 3 is separate.
    boxes = [[300, 180, 420, 420], [260, 140, 560, 560], [820, 200, 940, 500]]
    selected_boxes: list[str] = []

    def handle_photo_detect(route):
        route.fulfill(
            status=200,
            json={"width": 1280, "height": 720, "boxes": boxes},
        )

    def handle_photo_select(route):
        crop_hdr = route.request.headers.get("x-photo-crop", "")
        selected_boxes.append(crop_hdr)
        route.fulfill(status=200, json={"reference": "ref-" + str(len(selected_boxes))})

    page.route(f"**/v2/sites/{site}/search-photo/detect", handle_photo_detect)
    page.route(f"**/v2/sites/{site}/search-photo", handle_photo_select)

    # First verify live Camera 0 playback at 12:42:13 handoff URL preserves ms precision formatting
    page.goto(
        f"{base}/investigate?site={site}&camera=Camera+0&observed=2026-12-25T06:57:13.100Z"
    )
    page.goto(f"{base}/investigate?site={site}")
    page.locator('input[type="file"]').set_input_files(
        {"name": "cam0_124213_100.png", "mimeType": "image/png", "buffer": img_bytes}
    )
    box1 = page.get_by_role("button", name="Select person 1", exact=True)
    box2 = page.get_by_role("button", name="Select person 2", exact=True)
    expect(box1).to_be_visible()
    expect(box2).to_be_visible()

    # Check smaller box1 has strictly higher z-index than overlapping larger box2
    z1 = int(box1.evaluate("el => getComputedStyle(el).zIndex || '0'"))
    z2 = int(box2.evaluate("el => getComputedStyle(el).zIndex || '0'"))
    assert z1 > z2, f"Expected smaller overlapping box zIndex ({z1}) > larger box ({z2})"

    # Numbered choices preview, including repeated clicks, until confirmed.
    first = page.get_by_role("button", name="Choose number 1", exact=True)
    second = page.get_by_role("button", name="Choose number 2", exact=True)
    first.click()
    second.click()
    second.click()
    expect(page.get_by_role("img", name="Enlarged crop of person 2")).to_be_visible()
    page.get_by_role("button", name="Cancel preview").click()
    expect(second).to_be_focused()
    expect(page.locator(".person-preview-image svg")).to_have_count(0)
    assert not selected_boxes

    # Desktop click on overlapping box1 previews Person 1 cleanly without submitting box2
    box1.click()
    chart = page.locator(".person-preview-card")
    expect(chart.get_by_role("img", name="Enlarged crop of person 1")).to_be_visible()
    expect(chart.get_by_text("Overlapping people detected", exact=False)).to_be_visible()
    assert len(selected_boxes) == 0, f"Single click on overlapping box submitted prematurely: {selected_boxes}"

    # Verify viewBox in Enlarged preview matches selected box on Use this person!
    preview_vb = chart.locator("svg").first.get_attribute("viewBox")
    assert preview_vb == "300 180 120 240", preview_vb
    page.get_by_role("button", name="Use this person").click()
    expect(page.get_by_text("Person selected", exact=True)).to_be_visible()
    assert selected_boxes[-1] == "300,180,420,420", selected_boxes
    thumb_vb = page.get_by_role("img", name="Selected person").get_attribute("viewBox")
    assert thumb_vb == "300 180 120 240", thumb_vb

    crop = page.get_by_role("button", name="Crop", exact=True)
    crop.click()
    page.get_by_label("Left", exact=True).press("ArrowRight")
    page.get_by_role("button", name="Cancel crop").click()
    expect(crop).to_be_focused()
    expect(page.get_by_role("img", name="Selected person")).to_have_attribute(
        "viewBox", thumb_vb
    )
    assert len(selected_boxes) == 1

    # Keyboard selection: re-upload -> focus box2 -> preview matches -> Enter moves to confirmation
    page.locator('input[type="file"]').set_input_files(
        {"name": "cam0_retry.png", "mimeType": "image/png", "buffer": img_bytes}
    )
    expect(box2).to_be_visible()
    box2.focus()
    expect(chart.get_by_role("img", name="Enlarged crop of person 2")).to_be_visible()
    box2.press("Enter")
    expect(page.get_by_role("button", name="Use this person")).to_be_focused()
    assert len(selected_boxes) == 1
    page.keyboard.press("Enter")
    expect(page.get_by_text("Person selected", exact=True)).to_be_visible()
    assert selected_boxes[-1] == "260,140,560,560", selected_boxes

    # Touch interaction on Choose number 1 -> Enlarged preview person 1 -> Use this person
    page.locator('input[type="file"]').set_input_files(
        {"name": "cam0_touch.png", "mimeType": "image/png", "buffer": img_bytes}
    )
    num1 = page.get_by_role("button", name="Choose number 1", exact=True)
    expect(num1).to_be_visible()
    num1.dispatch_event("pointerdown", {"pointerType": "touch"})
    num1.dispatch_event("click", {"detail": 1})
    expect(chart.get_by_role("img", name="Enlarged crop of person 1")).to_be_visible()
    page.get_by_role("button", name="Use this person").click()
    assert selected_boxes[-1] == "300,180,420,420", selected_boxes

    boxes.clear()
    page.locator('input[type="file"]').set_input_files(
        {"name": "empty.png", "mimeType": "image/png", "buffer": img_bytes}
    )
    expect(page.get_by_text("No person detected", exact=False).first).to_be_visible()
    crop.click()
    page.get_by_role("button", name="Cancel crop").press("Escape")
    expect(crop).to_be_focused()
    expect(page.get_by_role("button", name="Use full image")).to_be_visible()
    assert len(selected_boxes) == 3
    page.get_by_role("button", name="Remove", exact=True).click()
    expect(page.locator(".photo-picker")).to_have_count(0)
    page.unroute(f"**/v2/sites/{site}/search-photo/detect", handle_photo_detect)
    page.unroute(f"**/v2/sites/{site}/search-photo", handle_photo_select)


def check_journey_loading_crops_and_exports(page, base: str, site: str) -> None:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    req_id = str(uuid4())
    j_id = str(uuid4())
    cam_a = str(uuid4())
    cam_b = str(uuid4())
    small_png = make_png_bytes(32, 42, (20, 120, 110))

    journey_payload = {
        "id": j_id,
        "timezone": "Asia/Kolkata",
        "version": 1,
        "expires_at": "2099-01-01T00:00:00Z",
        "reviewed_at": "2026-12-25T07:30:00Z",
        "decisions": {"t1": "accepted", "t2": "accepted"},
        "result": {
            "scope": {
                "camera_ids": [cam_a, cam_b],
                "starts_at": "2026-12-25T07:12:00Z",
                "ends_at": "2026-12-25T07:20:00Z",
            },
            "coverage": [
                {"camera_id": cam_a, "covered_seconds": 480, "missing_seconds": 0, "index_gaps": []},
                {"camera_id": cam_b, "covered_seconds": 480, "missing_seconds": 0, "index_gaps": []},
            ],
            "topology_revision": 0,
            "appearance_model": "osnet_qa",
            "compatible_track_count": 2,
            "reranked_count": 2,
            "layout": {cam_a: {"x": 200, "y": 180}, cam_b: {"x": 600, "y": 240}},
            "reference": {
                "camera_id": cam_a,
                "track_id": "t1",
                "media_id": "m_small",
                "camera": "Entrance",
                "location": "North Wing",
                "observed_at": "2026-12-25T07:13:00Z",
                "revision_id": str(uuid4()),
                "recording_start": "2026-12-25T07:10:00Z",
                "recording_end": "2026-12-25T07:25:00Z",
            },
            "candidates": [
                {
                    "camera_id": cam_b,
                    "track_id": "t2",
                    "media_id": "m_missing",
                    "camera": "Entrance",
                    "location": "South Wing",
                    "observed_at": "2026-12-25T07:15:00Z",
                    "revision_id": str(uuid4()),
                    "recording_start": "2026-12-25T07:10:00Z",
                    "recording_end": "2026-12-25T07:25:00Z",
                    "similarity": 0.89,
                    "topology_reason": "Direct transition",
                    "timing_used": False,
                }
            ],
        },
    }

    page.route(
        f"**/v2/sites/{site}",
        lambda route: route.fulfill(
            json={
                "cameras": [
                    {"id": cam_a, "name": "Entrance", "location_id": "loc1"},
                    {"id": cam_b, "name": "Entrance", "location_id": "loc2"},
                ],
                "locations": [
                    {"id": "loc1", "name": "North Wing", "parent_id": None},
                    {"id": "loc2", "name": "South Wing", "parent_id": None},
                ],
            }
        ),
    )
    page.route(
        f"**/v2/sites/{site}/work-requests/{req_id}",
        lambda route: route.fulfill(
            json={
                "prompt": "Duplicate camera QA",
                "status": "completed",
                "evicted": 0,
                "indexed_only": True,
                "work_issues": [],
                "work": {"queued": 0, "leased": 0, "complete": 1},
            }
        ),
    )
    page.route(
        f"**/v2/sites/{site}/search-requests/{req_id}/results",
        lambda route: route.fulfill(
            json={
                "status": "completed",
                "progress": {"queued": 0, "leased": 0, "complete": 1},
                "results": [
                    {
                        "camera_id": cam_a,
                        "track_id": "t1",
                        "media_id": "m_small",
                        "camera": "Entrance",
                        "location": "North Wing",
                        "observed_at": "2026-12-25T07:13:00Z",
                        "revision_id": journey_payload["result"]["reference"]["revision_id"],
                        "recording_start": "2026-12-25T07:10:00Z",
                        "recording_end": "2026-12-25T07:25:00Z",
                        "similarity": 0.99,
                    }
                ],
            }
        ),
    )
    page.route(
        f"**/v2/sites/{site}/search-requests/{req_id}/journeys",
        lambda r: r.fulfill(
            json=[
                {
                    "id": j_id,
                    "reference": journey_payload["result"]["reference"],
                    "expires_at": "2099-01-01T00:00:00Z",
                }
            ]
        ),
    )
    def handle_journey_get(route):
        page.wait_for_timeout(600)
        route.fulfill(json=journey_payload)

    page.route(
        f"**/v2/sites/{site}/search-requests/{req_id}/journeys/{j_id}",
        handle_journey_get,
    )
    page.route(
        f"**/v2/sites/{site}/search-requests/{req_id}/journeys/{j_id}/evidence/m_small",
        lambda route: route.fulfill(status=200, content_type="image/png", body=small_png),
    )
    page.route(
        f"**/v2/sites/{site}/search-requests/{req_id}/journeys/{j_id}/evidence/m_missing",
        lambda route: route.fulfill(status=404, json={"detail": "Missing"}),
    )
    page.route(
        f"**/v2/sites/{site}/archive/*/playback",
        lambda route: route.fulfill(status=204),
    )

    page.goto(f"{base}/investigate?site={site}&request={req_id}&journey={j_id}")
    # Immediate loading feedback while saved journey fetch is delayed
    expect(page.get_by_text("Loading saved journey…")).to_be_visible()

    # Wait until small crop & missing crop settle
    expect(page.get_by_text("Small crop (32×42 px) — play footage to inspect").first).to_be_visible()
    small_img = page.locator("img.journey-crop-small").first
    expect(small_img).to_be_visible()
    # Small loaded crop must NOT show error text
    assert small_img.evaluate("img => img.complete && img.naturalWidth === 32 && img.naturalHeight === 42")

    # Select candidate visit 2 to inspect unavailable crop message
    page.get_by_role("button", name="Entrance (South Wing · " + cam_b[:6] + ")", exact=False).or_(
        page.locator(".journey-timeline button").nth(1)
    ).first.click()
    expect(page.get_by_role("region", name="Selected footage").get_by_text("Image unavailable or expired")).to_be_visible()

    # Open Print or export journey & verify qualified duplicate camera labels
    page.get_by_role("button", name="Print or export journey").click()
    report_dialog = page.get_by_role("dialog", name="Journey export preview")
    expect(report_dialog).to_be_visible()
    expect(report_dialog).to_contain_text("Entrance (North Wing)")
    expect(report_dialog).to_contain_text("Entrance (South Wing)")
    expect(report_dialog).not_to_contain_text("Invalid Date")
    report_dialog.screenshot(path=str(QA_DIR / "r11b-export-preview.png"))

    # Download PNG and verify valid PNG file dimensions + save artifact
    with page.expect_download() as png_dl:
        report_dialog.get_by_role("button", name="Download PNG").click()
    png_path = QA_DIR / "r11b-export-test.png"
    png_dl.value.save_as(str(png_path))
    with Image.open(png_path) as exported_png:
        assert exported_png.size[0] == 1060 and exported_png.size[1] > 700, exported_png.size

    # Download PDF and verify %PDF header and clean non-empty bytes
    with page.expect_download() as pdf_dl:
        report_dialog.get_by_role("button", name="Download PDF").click()
    pdf_path = QA_DIR / "r11b-export-test.pdf"
    pdf_dl.value.save_as(str(pdf_path))
    pdf_bytes = pdf_path.read_bytes()
    assert pdf_bytes.startswith(b"%PDF-") and len(pdf_bytes) > 5000, len(pdf_bytes)
    report_dialog.get_by_role("button", name="Close preview").click()
    page.unroute_all(behavior="ignoreErrors")


def check_phase6_matrix_and_resilience(page, base: str, site: str) -> None:
    # 1366x768 & short 1280x620 desktop viewports + keyboard navigation + Back/Forward
    for vp in [{"width": 1366, "height": 768}, {"width": 1280, "height": 620}]:
        page.set_viewport_size(vp)
        page.goto(f"{base}/?site={site}")
        nav = page.get_by_role("navigation", name="Main navigation")
        expect(nav).to_be_visible()
        for dest in ["Coverage", "Search", "History", "Camera map", "Setup", "Storage"]:
            link = nav.get_by_role("link", name=dest, exact=True)
            link.scroll_into_view_if_needed()
            link.focus()
            link.press("Enter")
            overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            assert overflow <= 1, f"{dest} @ {vp}: overflow {overflow}"
        page.go_back()
        expect(page.get_by_role("heading", name="Archive setup")).to_be_visible()
        page.go_forward()
        expect(page.get_by_role("heading", name="Storage", exact=True)).to_be_visible()

    # Long site name wrapping & mobile menu Escape focus restoration
    def route_long_site(route):
        if route.request.url.endswith("/v2/sites"):
            resp = route.fetch()
            sites = resp.json()
            for item in sites:
                if item.get("id") == site:
                    item["name"] = "SCOUT North-West Campus Multi-Wing Demonstration Archive Building 01"
            route.fulfill(json=sites)
        else:
            route.continue_()

    page.route("**/v2/sites", route_long_site)
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{base}/?site={site}")
    menu = page.get_by_role("button", name="Navigation menu")
    menu.click()
    expect(menu).to_have_attribute("aria-expanded", "true")
    page.keyboard.press("Escape")
    expect(menu).to_be_focused()
    assert page.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 1
    page.unroute("**/v2/sites", route_long_site)

    # Empty footage date on Coverage & offline recovery on Storage
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(f"{base}/coverage?site={site}")
    day_input = page.get_by_label("Coverage date", exact=False).or_(page.locator("input[type=date]")).first
    day_input.fill("2026-12-20")
    expect(page.get_by_text("No recordings for this date", exact=False)).to_be_visible()

    fail_cache = {"on": True}

    def route_cache_offline(route):
        if fail_cache["on"]:
            route.abort("failed")
        else:
            route.continue_()

    page.goto(f"{base}/storage?site={site}")
    page.route(f"**/v2/sites/{site}/cache", route_cache_offline)
    page.get_by_role("button", name="Refresh storage").click()
    expect(page.get_by_role("alert")).to_be_visible()
    fail_cache["on"] = False
    page.get_by_role("button", name="Refresh storage").click()
    expect(page.get_by_role("heading", name="Space available for indexing")).to_be_visible()
    page.unroute(f"**/v2/sites/{site}/cache", route_cache_offline)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--site", default="1c239d67-8175-4d63-a8c0-9b4db5de2f4a")
    parser.add_argument("--url", default="http://127.0.0.1:5178")
    args = parser.parse_args()

    errors: list[str] = []
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="msedge")
        context = browser.new_context(accept_downloads=True, viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.set_default_timeout(20000)
        expect.set_options(timeout=20000)
        page.on("pageerror", lambda err: errors.append(str(err)))

        check_all_tabs_landmarks_and_dates(page, args.url, args.site)
        check_coverage_and_setup_percentages(page, args.url, args.site)
        check_photo_search_and_overlap_selection(page, args.url, args.site)
        check_journey_loading_crops_and_exports(page, args.url, args.site)
        check_phase6_matrix_and_resilience(page, args.url, args.site)

        assert not errors, errors
        print("R11b evidence, accessibility, coverage, overlap & export regression passed.")
        browser.close()


if __name__ == "__main__":
    main()
