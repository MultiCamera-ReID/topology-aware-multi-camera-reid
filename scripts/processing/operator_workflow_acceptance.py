"""H4/H5 acceptance walkthrough for Sections 5B-5G & Section 6 on an isolated disposable stack."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from uuid import uuid4

from PIL import Image
from playwright.sync_api import expect, sync_playwright


def _nav(page, name: str) -> None:
    menu = page.get_by_role("button", name="Navigation menu")
    if menu.is_visible() and menu.get_attribute("aria-expanded") != "true":
        menu.click()
    page.get_by_role("navigation", name="Main navigation").get_by_role("link", name=name, exact=True).click()


def _feature_work_total(page, api_url: str, site_id: str) -> int:
    inv = page.request.get(f"{api_url}/v2/sites/{site_id}/indexing-schedules/workspace").json()
    cams = inv["progress"]["cameras"]
    return sum(
        c["appearance"]["count"] + c["semantic"]["count"] + c["tracking"]["count"]
        for c in cams.values()
    )


def _search_and_investigate(
    page, url: str, api_url: str, site_id: str, *, mode: str, fixture_img: Path | None, label: str, out_dir: Path
) -> dict:
    before_jobs = _feature_work_total(page, api_url, site_id)
    page.goto(f"{url}/investigate?site={site_id}", wait_until="domcontentloaded")
    prompt = page.get_by_role("textbox", name="What are you looking for?")

    if mode in ("image", "combined") and fixture_img is not None:
        with page.expect_response(lambda r: "/search-photo/detect" in r.url, timeout=30000) as det:
            page.locator('input[type="file"]').set_input_files(str(fixture_img))
        assert det.value.ok, det.value.status
        selected = page.get_by_text("Person selected", exact=True)
        if not selected.is_visible():
            person1 = page.get_by_role("button", name="Person 1", exact=False).or_(
                page.get_by_role("button", name="Choose number 1", exact=False)
            ).first
            expect(person1).to_be_visible(timeout=15000)
            use_btn = page.get_by_role("button", name="Use this person", exact=True)
            person1.click()
            if use_btn.is_visible():
                expect(use_btn).to_be_enabled(timeout=10000)
                with page.expect_response(lambda r: r.url.endswith("/search-photo") and r.request.method == "PUT", timeout=20000) as sel:
                    use_btn.click()
                assert sel.value.ok, sel.value.status
            expect(selected).to_be_visible(timeout=15000)

    if mode == "text":
        prompt.fill("Person in a red jacket between 12:55 and 12:57 on 25 December 2026")
    elif mode == "combined":
        prompt.fill("red jacket between 12:55 and 12:57 on 25 December 2026")
    else:
        page.get_by_role("button", name="Set date and time", exact=True).click()
        page.get_by_label("Start", exact=True).fill("2026-12-25T12:55:00")
        page.get_by_label("End", exact=True).fill("2026-12-25T12:57:00")

    with page.expect_response(lambda r: r.url.endswith("/search-plans") and r.request.method == "POST", timeout=30000) as plan_resp:
        page.get_by_role("button", name="Review search", exact=True).click()
    assert plan_resp.value.ok, plan_resp.value.status
    plan_json = plan_resp.value.json()
    assert plan_json["status"] == "ready", plan_json

    with page.expect_response(lambda r: "/submit" in r.url and r.request.method == "POST", timeout=30000) as sub_resp:
        page.get_by_role("button", name="Search indexed footage", exact=True).click()
    assert sub_resp.value.ok, sub_resp.value.status
    req_id = sub_resp.value.json()["id"]

    # Wait for results visible -> Lock person -> Review indexed coverage -> Find further sightings
    lock_btn = page.get_by_role("button", name="Lock person", exact=True).first
    expect(lock_btn).to_be_visible(timeout=60000)
    lock_btn.click()

    expect(page.get_by_role("heading", name="Locked sighting", exact=True)).to_be_visible(timeout=20000)
    page.get_by_role("button", name="Review indexed coverage", exact=True).click()
    find_more = page.get_by_role("button", name="Find further sightings", exact=True)
    expect(find_more).to_be_enabled(timeout=20000)
    with page.expect_response(lambda r: "/evaluate" in r.url and r.request.method == "POST", timeout=45000) as eval_resp:
        find_more.click()
    assert eval_resp.value.ok, eval_resp.value.status
    journey_id = eval_resp.value.json()["id"]

    # Review next sighting -> Accept sighting -> Undo decision -> Accept sighting
    accepted_one = False
    review_next = page.get_by_role("button", name="Review next sighting", exact=True)
    if review_next.is_visible():
        review_next.click()
        accept_btn = page.get_by_role("button", name="Accept sighting", exact=True)
        expect(accept_btn).to_be_visible(timeout=10000)
        accept_btn.click()
        accepted_one = True
        undo_btn = page.get_by_role("button", name="Undo decision", exact=True)
        expect(undo_btn).to_be_enabled()
        undo_btn.click()
        review_next.click()
        accept_btn.click()

    # D-02 check 1 (unsaved first journey): must offer Save and preview, NOT Preview last saved review
    export_btn = page.get_by_role("button", name="Print or export journey", exact=True)
    export_btn.click()
    save_and_prev = page.get_by_role("button", name="Save and preview", exact=True)
    prev_last = page.get_by_role("button", name="Preview last saved review", exact=True)
    expect(save_and_prev).to_be_visible()
    d02_unsaved_only_save_and_preview = not prev_last.is_visible()

    with page.expect_response(lambda r: f"/journeys/{journey_id}/review" in r.url and r.request.method == "PUT", timeout=20000) as save_resp:
        save_and_prev.click()
    assert save_resp.value.ok, save_resp.value.status

    report_dialog = page.get_by_role("dialog", name="Journey export preview")
    expect(report_dialog).to_be_visible(timeout=15000)
    report_text = report_dialog.inner_text()
    assert "Reference" in report_text
    assert "Unreviewed" not in report_text

    # Download PNG and PDF
    with page.expect_download(timeout=20000) as png_dl:
        report_dialog.get_by_role("button", name="Download PNG", exact=True).click()
    png_path = out_dir / f"{label}.png"
    png_dl.value.save_as(str(png_path))
    with Image.open(png_path) as im:
        png_dims = list(im.size)

    with page.expect_download(timeout=20000) as pdf_dl:
        report_dialog.get_by_role("button", name="Download PDF", exact=True).click()
    pdf_path = out_dir / f"{label}.pdf"
    pdf_dl.value.save_as(str(pdf_path))
    pdf_bytes = pdf_path.read_bytes()
    assert pdf_bytes.startswith(b"%PDF-") and len(pdf_bytes) > 4000

    report_dialog.get_by_role("button", name="Close preview", exact=True).click()

    # D-02 check 2 (edited previously saved journey): must offer BOTH Save and preview AND Preview last saved review
    d02_edited_has_both = False
    if review_next.is_visible():
        review_next.click()
        rej_btn = page.get_by_role("button", name="Reject sighting", exact=True)
        if rej_btn.is_visible():
            rej_btn.click()
            export_btn.click()
            expect(save_and_prev).to_be_visible()
            expect(prev_last).to_be_visible()
            d02_edited_has_both = True
            prev_last.click()
            expect(report_dialog).to_be_visible()
            assert "Reference" in report_dialog.inner_text()
            report_dialog.get_by_role("button", name="Close preview", exact=True).click()
            page.get_by_role("button", name="Undo decision", exact=True).click()

    # Reopen from History
    _nav(page, "History")
    saved_pill = page.get_by_role("button", name="Saved journeys", exact=True)
    if saved_pill.is_visible() and saved_pill.get_attribute("aria-pressed") != "true":
        saved_pill.click()
    j_link = page.locator(f'a[href*="request={req_id}"][href*="journey={journey_id}"]').first
    expect(j_link).to_be_visible(timeout=15000)
    j_link.click()
    expect(page.get_by_role("heading", name="Saved journey", exact=True)).to_be_visible(timeout=15000)

    after_jobs = _feature_work_total(page, api_url, site_id)
    assert after_jobs == before_jobs, f"Indexing job leak: {before_jobs} -> {after_jobs}"
    return {
        "mode": mode,
        "request_id": req_id,
        "journey_id": journey_id,
        "accepted_candidate": accepted_one,
        "d02_unsaved_only_save_and_preview": d02_unsaved_only_save_and_preview,
        "d02_edited_has_both": d02_edited_has_both,
        "png_dims": png_dims,
        "pdf_bytes": len(pdf_bytes),
        "jobs_before": before_jobs,
        "jobs_after": after_jobs,
    }


def _select_cam_option(select_loc, cam_prefix: str) -> None:
    val = select_loc.evaluate(
        """(el, pref) => {
            const opt = Array.from(el.options).find(o => o.text.startsWith(pref + ' ') || o.text === pref || o.text.startsWith(pref + '·'));
            return opt ? opt.value : '';
        }""",
        cam_prefix,
    )
    assert val, f"Camera option not found: {cam_prefix}"
    select_loc.select_option(val)


def check_map_revision_lifecycle_e2e(page, url: str, api_url: str, site_id: str) -> dict:
    # Ensure map starts off, clean draft/publish sequence on disposable test_h4h5_qa DB
    _nav(page, "Camera map")
    expect(page.get_by_role("heading", name="Camera map", exact=True)).to_be_visible()

    # Check Diagram view / List view / zoom buttons / Suggest once / Keep suggesting
    page.get_by_role("button", name="List view", exact=True).click()
    expect(page.get_by_role("button", name="Fit map to view", exact=True)).to_be_hidden()
    page.get_by_role("button", name="Diagram view", exact=True).click()
    expect(page.get_by_role("button", name="Fit map to view", exact=True)).to_be_visible()

    # Auto-arrange preview + apply
    page.get_by_role("button", name="Auto-arrange", exact=True).click()
    apply_layout = page.get_by_role("button", name="Apply layout", exact=True)
    if apply_layout.is_visible():
        apply_layout.click()

    # Choose two cameras not yet linked from Camera 0 via deterministic New connection form
    expect(page.get_by_role("button", name="Connect two cameras", exact=True)).to_be_visible(timeout=15000)
    conn_panel = page.get_by_role("complementary", name="Map connections")
    conn_text = conn_panel.inner_text()
    all_targets = [f"Camera {i}" for i in range(1, 8)]
    target_a = next(c for c in all_targets if f"Camera 0 → {c}" not in conn_text)
    target_b = next(c for c in all_targets if c != target_a and f"Camera 0 → {c}" not in conn_text)

    new_conn = conn_panel.get_by_role("button", name="New connection", exact=True)
    if new_conn.is_visible():
        new_conn.click()
    _select_cam_option(page.locator('aside.site-map-inspector select[name="from"]'), "Camera 0")
    _select_cam_option(page.locator('aside.site-map-inspector select[name="to"]'), target_a)
    conn_panel.get_by_role("button", name="Add connection", exact=True).click()

    save_btn = page.get_by_role("button", name="Save map", exact=True)
    if save_btn.is_enabled():
        save_btn.click()
        expect(page.get_by_text("Draft saved", exact=True)).to_be_visible(timeout=10000)

    page.get_by_role("button", name="Review changes", exact=True).click()
    with page.expect_response(lambda r: r.url.endswith("/topology") and r.request.method == "POST", timeout=15000) as pub_a:
        page.get_by_role("button", name="Publish map", exact=True).click()
    assert pub_a.value.ok, pub_a.status if hasattr(pub_a.value, "status") else pub_a.value
    rev_a = pub_a.value.json()["revision"]

    page.get_by_role("button", name="Use this map for search", exact=True).click()
    expect(page.get_by_text(f"New searches use published revision {rev_a}.", exact=True)).to_be_visible(timeout=10000)

    # Search using Rev A, submit, lock & save journey
    _nav(page, "Search")
    prompt = page.get_by_role("textbox", name="What are you looking for?")
    prompt.fill("Person in a red jacket near Staircase between 12:45 and 12:47 on 25 December 2026")
    with page.expect_response(lambda r: r.url.endswith("/search-plans") and r.request.method == "POST", timeout=25000) as pa_resp:
        page.get_by_role("button", name="Review search", exact=True).click()
    pa = pa_resp.value.json()
    assert pa["interpretation"]["topology_revision"] == rev_a, pa
    rev_a_cam_count = len(pa["interpretation"]["camera_scope"]["included_camera_ids"])
    assert rev_a_cam_count >= 2, pa["interpretation"]["camera_scope"]

    with page.expect_response(lambda r: "/submit" in r.url and r.request.method == "POST", timeout=25000) as sub_a:
        page.get_by_role("button", name="Search indexed footage", exact=True).click()
    req_a = sub_a.value.json()["id"]
    lock_btn = page.get_by_role("button", name="Lock person", exact=True).first
    expect(lock_btn).to_be_visible(timeout=45000)
    lock_btn.click()
    expect(page.get_by_role("heading", name="Locked sighting", exact=True)).to_be_visible(timeout=20000)
    page.get_by_role("button", name="Review indexed coverage", exact=True).click()
    find_a = page.get_by_role("button", name="Find further sightings", exact=True)
    expect(find_a).to_be_enabled(timeout=20000)
    with page.expect_response(lambda r: "/evaluate" in r.url and r.request.method == "POST", timeout=45000) as j_a_resp:
        find_a.click()
    assert j_a_resp.value.ok, j_a_resp.value.status
    journey_a = j_a_resp.value.json()["id"]
    with page.expect_response(lambda r: f"/journeys/{journey_a}/review" in r.url and r.request.method == "PUT", timeout=20000) as save_a:
        page.get_by_role("button", name="Save reviewed journey", exact=True).click()
    assert save_a.value.ok, save_a.value.status

    # Create a second Search proposal using Rev A (do NOT submit yet)
    page.goto(f"{url}/investigate?site={site_id}", wait_until="domcontentloaded")
    prompt = page.get_by_role("textbox", name="What are you looking for?")
    prompt.fill("Person in a red jacket near Staircase between 12:55 and 12:57 on 25 December 2026")
    with page.expect_response(lambda r: r.url.endswith("/search-plans") and r.request.method == "POST", timeout=25000) as stale_plan_resp:
        page.get_by_role("button", name="Review search", exact=True).click()
    stale_plan = stale_plan_resp.value.json()
    assert stale_plan["interpretation"]["topology_revision"] == rev_a, stale_plan
    stale_plan_id = stale_plan["processing"]["plan_id"]

    # Publish & activate Rev B (add Camera 0 -> target_b)
    _nav(page, "Camera map")
    if new_conn.is_visible():
        new_conn.click()
    _select_cam_option(page.locator('aside.site-map-inspector select[name="from"]'), "Camera 0")
    _select_cam_option(page.locator('aside.site-map-inspector select[name="to"]'), target_b)
    conn_panel.get_by_role("button", name="Add connection", exact=True).click()
    page.get_by_role("button", name="Review changes", exact=True).click()
    with page.expect_response(lambda r: r.url.endswith("/topology") and r.request.method == "POST", timeout=15000) as pub_b:
        page.get_by_role("button", name="Publish map", exact=True).click()
    rev_b = pub_b.value.json()["revision"]
    assert rev_b > rev_a

    rev_sel = page.locator(".site-map-activation select").first
    rev_sel.select_option(str(rev_b))
    page.get_by_role("button", name="Use this map for search", exact=True).click()
    expect(page.get_by_text(f"New searches use published revision {rev_b}.", exact=True)).to_be_visible(timeout=10000)

    # Verify stale Rev A proposal returns 409 when submitted directly via API, AND UI Update proposal replans with Rev B
    stale_submit = page.request.post(
        f"{api_url}/v2/sites/{site_id}/search-plans/{stale_plan_id}/submit",
        headers={"Idempotency-Key": f"stale-{uuid4().hex[:12]}"},
    )
    assert stale_submit.status == 409, stale_submit.text()

    _nav(page, "Search")
    update_btn = page.get_by_role("button", name="Update proposal", exact=True)
    expect(update_btn).to_be_visible(timeout=10000)
    with page.expect_response(lambda r: r.url.endswith("/search-plans") and r.request.method == "POST", timeout=25000) as pb_resp:
        update_btn.click()
    pb = pb_resp.value.json()
    assert pb["interpretation"]["topology_revision"] == rev_b, pb
    assert len(pb["interpretation"]["camera_scope"]["included_camera_ids"]) == rev_a_cam_count + 1, pb["interpretation"]["camera_scope"]

    with page.expect_response(lambda r: "/submit" in r.url and r.request.method == "POST", timeout=25000) as sub_b:
        page.get_by_role("button", name="Search indexed footage", exact=True).click()
    assert sub_b.value.ok, sub_b.value.status

    # Reopen original saved investigation (Rev A) from History and confirm it retains Rev A + loads evidence
    _nav(page, "History")
    saved_pill = page.get_by_role("button", name="Saved journeys", exact=True)
    if saved_pill.is_visible() and saved_pill.get_attribute("aria-pressed") != "true":
        saved_pill.click()
    page.locator(f'a[href*="request={req_a}"][href*="journey={journey_a}"]').first.click()
    expect(page.get_by_role("heading", name="Saved journey", exact=True)).to_be_visible(timeout=15000)
    saved_j = page.request.get(f"{api_url}/v2/sites/{site_id}/search-requests/{req_a}/journeys/{journey_a}").json()
    assert saved_j["result"]["topology_revision"] == rev_a, saved_j

    # Disable map usage -> verify appearance-only exact Camera 0 scope for Staircase
    _nav(page, "Camera map")
    page.get_by_role("button", name="Turn off map for search", exact=True).click()
    expect(page.get_by_role("region", name="Camera map for search").get_by_text("Map use is off for new searches.", exact=True)).to_be_visible(timeout=10000)
    page.goto(f"{url}/investigate?site={site_id}", wait_until="domcontentloaded")
    prompt = page.get_by_role("textbox", name="What are you looking for?")
    prompt.fill("Person in a red jacket near Staircase between 12:45 and 12:47 on 25 December 2026")
    with page.expect_response(lambda r: r.url.endswith("/search-plans") and r.request.method == "POST", timeout=25000) as off_resp:
        page.get_by_role("button", name="Review search", exact=True).click()
    poff = off_resp.value.json()
    assert not poff["interpretation"]["topology_aware"] and poff["interpretation"]["topology_revision"] in (None, 0) and len(poff["interpretation"]["camera_scope"]["included_camera_ids"]) == 1, poff

    return {
        "rev_a": rev_a,
        "rev_b": rev_b,
        "stale_submit_status": stale_submit.status,
        "reopened_req_a_rev": saved_j["result"]["topology_revision"],
        "map_off_cameras": len(poff["interpretation"]["camera_scope"]["included_camera_ids"]),
    }


def check_history_setup_storage(page, url: str, api_url: str, site_id: str) -> dict:
    # History filter, rename, pin
    page.goto(f"{url}/history?site={site_id}", wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name="Search history", exact=True)).to_be_visible()
    rename_btn = page.get_by_role("button", name="Rename", exact=True).first
    rename_btn.click()
    name_input = page.get_by_role("textbox", name="Investigation name", exact=False).or_(
        page.locator(".history-card input[type='text']")
    ).first
    test_name = f"H4H5 Verified {uuid4().hex[:6]}"
    name_input.fill(test_name)
    page.get_by_role("button", name="Save name", exact=True).first.click()
    expect(page.get_by_text(test_name, exact=False).first).to_be_visible(timeout=10000)
    pin_btn = page.get_by_role("button", name="Pin search", exact=True).first
    if pin_btn.is_visible():
        pin_btn.click()
        expect(page.get_by_role("button", name="Unpin search", exact=True).first).to_be_visible(timeout=10000)

    # Storage preview and cancel (zero changes)
    _nav(page, "Storage")
    expect(page.get_by_role("heading", name="Storage", exact=True)).to_be_visible()
    before_cache = page.request.get(f"{api_url}/v2/sites/{site_id}/cache").json()
    page.get_by_text("Clean up search data", exact=True).click()
    page.get_by_role("button", name="Preview cleanup", exact=True).click()
    cancel_cleanup = page.get_by_role("button", name="Cancel cleanup", exact=True).or_(
        page.get_by_role("button", name="Cancel", exact=True)
    ).first
    expect(cancel_cleanup).to_be_visible(timeout=10000)
    cancel_cleanup.click()
    after_cache = page.request.get(f"{api_url}/v2/sites/{site_id}/cache").json()
    assert before_cache["usage"] == after_cache["usage"] and before_cache["policy"] == after_cache["policy"]

    # Disposable Setup test on a temporary standard site inside test_h4h5_qa (does not mutate SCOUT)
    temp_site = page.request.post(
        f"{api_url}/v2/sites",
        data={"name": f"H4H5 Setup Disposable {uuid4().hex[:6]}", "timezone": "Asia/Kolkata"},
    ).json()["id"]
    page.goto(f"{url}/registry?site={temp_site}", wait_until="domcontentloaded")
    # Invalid path check
    paste_btn = page.get_by_role("button", name="Paste path", exact=True)
    paste_btn.click()
    path_in = page.get_by_label("Folder path on the PersonReId server", exact=True)
    path_in.fill("/archive/nonexistent-h4h5-folder")
    page.get_by_role("button", name="Scan folder", exact=True).click()
    expect(page.get_by_role("alert").first).to_be_visible(timeout=10000)

    # Valid SCOUT folder read-only connect -> Scan folder -> supply Recording start override for cam_0 -> Connect and start indexing
    path_in.fill("/archive/scout_sequence_1_mp4")
    page.get_by_role("button", name="Scan folder", exact=True).click()
    expect(page.get_by_role("heading", name=re.compile(r"8 cameras found"), exact=False)).to_be_visible(timeout=20000)
    page.get_by_label("Recording start override", exact=True).first.fill("2026-12-25T12:40:04")
    page.get_by_label("Include in registration", exact=True).first.check()
    connect_btn = page.get_by_role("button", name="Connect and start indexing", exact=True)
    expect(connect_btn).to_be_enabled(timeout=10000)
    connect_btn.click()
    # Connecting a 1.7 GB MP4 over bind-mount computes full file digest; wait up to 90s
    expect(page.get_by_text("1 recording connected.", exact=True)).to_be_visible(timeout=90000)
    page.get_by_role("button", name="Close", exact=True).click()
    expect(page.get_by_role("button", name="Add folder", exact=True)).to_be_visible(timeout=15000)

    # Re-scan check (duplicate/already registered folder stays recognized cleanly)
    page.get_by_role("button", name="Add folder", exact=True).click()
    page.get_by_role("button", name="Paste path", exact=True).click()
    page.get_by_label("Folder path on the PersonReId server", exact=True).fill("/archive/scout_sequence_1_mp4")
    page.get_by_role("button", name="Scan folder", exact=True).click()
    expect(page.get_by_text("1 already registered", exact=False).or_(page.get_by_text("Registered", exact=True)).first).to_be_visible(timeout=20000)

    # Global pause & resume + per-camera pause & resume on disposable Setup site
    pause_all = page.get_by_role("button", name="Pause all", exact=True)
    if pause_all.is_visible():
        pause_all.click()
        resume_all = page.get_by_role("button", name="Resume all", exact=True).or_(
            page.get_by_role("button", name="Resume indexing", exact=True)
        ).first
        expect(resume_all).to_be_visible(timeout=10000)
        resume_all.click()
        expect(pause_all).to_be_visible(timeout=10000)
    cam_switch = page.get_by_role("switch", name="Index cam_0", exact=True)
    if cam_switch.is_visible():
        cam_switch.click()
        expect(cam_switch).not_to_be_checked(timeout=10000)
        cam_switch.click()
        expect(cam_switch).to_be_checked(timeout=10000)

    return {
        "history_renamed": test_name,
        "storage_cancel_preserved": True,
        "disposable_setup_site": temp_site,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:5180")
    parser.add_argument("--api", default="http://127.0.0.1:8079")
    parser.add_argument("--site", default="1c239d67-8175-4d63-a8c0-9b4db5de2f4a")
    parser.add_argument("--fixture", default="artifacts/qa/r11h/fixtures/cam0_124213_100.jpg")
    parser.add_argument("--out", default="artifacts/qa/h4h5/workflow_acceptance.json")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    out_path = Path(args.out)
    exports_dir = out_path.parent / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)
    fixture_img = Path(args.fixture)
    assert fixture_img.is_file(), fixture_img

    errors: list[str] = []
    report: dict = json.loads(out_path.read_text(encoding="utf-8")) if args.resume and out_path.exists() else {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
        page = ctx.new_page()
        page.set_default_timeout(30000)
        expect.set_options(timeout=20000)
        page.on("pageerror", lambda err: errors.append(str(err)))

        if not report.get("coverage_handoff_ok"):
            # Coverage handoff check (5B)
            page.goto(f"{args.url}/investigate?site={args.site}", wait_until="domcontentloaded")
            page.get_by_role("textbox", name="What are you looking for?").fill("Preserved coverage return draft")
            _nav(page, "Coverage")
            page.locator(".timeline details.panel summary").first.click()
            page.locator(".timeline details.panel").first.get_by_role("link", name="Search this interval").first.click()
            expect(page.get_by_role("textbox", name="What are you looking for?")).to_have_value("")
            _nav(page, "Search")
            expect(page.get_by_role("textbox", name="What are you looking for?")).to_have_value("Preserved coverage return draft")
            report["coverage_handoff_ok"] = True
            out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

        if "map_revision_14step" not in report:
            report["map_revision_14step"] = check_map_revision_lifecycle_e2e(page, args.url, args.api, args.site)
            out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

        if "investigation_text" not in report:
            report["investigation_text"] = _search_and_investigate(
                page, args.url, args.api, args.site, mode="text", fixture_img=None, label="inv_text", out_dir=exports_dir
            )
            out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

        if "investigation_image" not in report:
            report["investigation_image"] = _search_and_investigate(
                page, args.url, args.api, args.site, mode="image", fixture_img=fixture_img, label="inv_img", out_dir=exports_dir
            )
            out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

        if "investigation_combined" not in report:
            report["investigation_combined"] = _search_and_investigate(
                page, args.url, args.api, args.site, mode="combined", fixture_img=fixture_img, label="inv_comb", out_dir=exports_dir
            )
            out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

        if "history_setup_storage" not in report:
            report["history_setup_storage"] = check_history_setup_storage(page, args.url, args.api, args.site)
            out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        report["page_errors"] = errors
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        ctx.close()
        browser.close()

    print(json.dumps(report, indent=2))
    assert not errors, errors


if __name__ == "__main__":
    main()
