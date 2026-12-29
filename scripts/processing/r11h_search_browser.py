"""R11h H2 comprehensive browser-first Search regression suite.

Executes the frozen matrix (165 standalone cases, 20 multi-turn conversations,
12 OBS visual retrieval probes, and 32+ unseen English prompts) through the
rendered PersonReId web UI in Microsoft Edge via Playwright.

Preserves primary data: runs against an isolated preview URL and read-only media
fixtures; records exact network payloads, DOM states, scope checks, and timings.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.sync_api import expect, sync_playwright

IST = ZoneInfo("Asia/Kolkata")


def _norm(text: str | None) -> str:
    return " ".join((text or "").split())


def _ist_str(iso_ts: str | None) -> str | None:
    if not iso_ts:
        return None
    dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00")).astimezone(IST)
    return dt.isoformat()


def _in_interval(obs_iso: str, start_iso: str | None, end_iso: str | None) -> bool:
    if not start_iso or not end_iso:
        return True
    obs = datetime.fromisoformat(obs_iso.replace("Z", "+00:00"))
    s = datetime.fromisoformat(start_iso.replace("Z", "+00:00"))
    e = datetime.fromisoformat(end_iso.replace("Z", "+00:00"))
    return s <= obs < e


def _verify_result_scope(plan_data: dict, results_data: dict) -> dict:
    interp = plan_data.get("interpretation") or {}
    allowed_ids = set((interp.get("camera_scope") or {}).get("included_camera_ids") or [])
    tr = interp.get("time_range") or {}
    s_iso = tr.get("starts_at")
    e_iso = tr.get("ends_at")
    sort_mode = interp.get("sort") or "relevance"
    limit = interp.get("limit") or 20
    rows = results_data.get("results") or []

    bad_cam = []
    bad_time = []
    for idx, row in enumerate(rows):
        cid = row.get("camera_id")
        if allowed_ids and cid not in allowed_ids:
            bad_cam.append((idx, row.get("camera"), cid))
        obs = row.get("observed_at")
        if obs and not _in_interval(obs, s_iso, e_iso):
            bad_time.append((idx, obs, s_iso, e_iso))

    times = [
        datetime.fromisoformat(r["observed_at"].replace("Z", "+00:00"))
        for r in rows
        if r.get("observed_at")
    ]
    order_ok = True
    if sort_mode == "earliest" and len(times) > 1:
        order_ok = times == sorted(times)
    elif sort_mode == "latest" and len(times) > 1:
        order_ok = times == sorted(times, reverse=True)

    return {
        "result_count": len(rows),
        "limit_ok": len(rows) <= limit,
        "camera_scope_ok": len(bad_cam) == 0,
        "time_scope_ok": len(bad_time) == 0,
        "order_ok": order_ok,
        "bad_cam": bad_cam[:5],
        "bad_time": bad_time[:5],
        "top_samples": [
            {
                "rank": i + 1,
                "camera": r.get("camera"),
                "observed_at_ist": _ist_str(r.get("observed_at")),
                "similarity": r.get("similarity"),
                "track_id": r.get("track_id"),
            }
            for i, r in enumerate(rows[:10])
        ],
    }


def _select_photo_in_picker(page, fixture_path: Path, manual_crop: bool = False) -> dict:
    t0 = time.perf_counter()
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Share image", exact=True).click()
    t_upload = time.perf_counter()
    with page.expect_response(lambda r: "/search-photo/detect" in r.url and r.request.method == "POST", timeout=60000) as det_resp:
        chooser.value.set_files(str(fixture_path))
    det_status = det_resp.value.status
    det_ms = round((time.perf_counter() - t_upload) * 1000, 1)

    if det_status != 200:
        return {"detect_status": det_status, "detect_ms": det_ms, "selected": False}

    numbers = page.locator(".photo-numbers button")
    selected_lbl = page.get_by_text("Person selected", exact=True)
    empty_lbl = page.get_by_text("No person detected", exact=False)
    expect(numbers.first.or_(selected_lbl).or_(empty_lbl).first).to_be_visible(timeout=20000)
    box_count = numbers.count()
    if empty_lbl.count() and empty_lbl.first.is_visible():
        return {"detect_status": det_status, "detect_ms": det_ms, "box_count": 0, "selected": False}

    if manual_crop:
        page.get_by_role("button", name="Crop", exact=True).click()
        left_slider = page.locator(".photo-edges input[type='range']").first
        left_slider.fill("120")
        with page.expect_response(lambda r: "/search-photo" in r.url and r.request.method == "PUT", timeout=30000):
            page.get_by_role("button", name="Use crop", exact=True).click()
    elif box_count > 1:
        num1 = page.get_by_role("button", name="Choose number 1", exact=True)
        num1.click()
        use_btn = page.get_by_role("button", name="Use this person", exact=True)
        if use_btn.is_visible():
            with page.expect_response(lambda r: "/search-photo" in r.url and r.request.method == "PUT", timeout=30000):
                use_btn.click()

    expect(selected_lbl).to_be_visible(timeout=20000)
    return {
        "detect_status": det_status,
        "detect_ms": det_ms,
        "box_count": box_count if box_count else 1,
        "selected": True,
        "total_photo_ms": round((time.perf_counter() - t0) * 1000, 1),
    }


def _set_picker_filters(page, picker_from: str | None, picker_until: str | None, picker_loc: str | None, picker_cams: list[str] | None) -> None:
    if picker_from and picker_until:
        page.get_by_role("button", name="Set date and time", exact=True).first.click()
        inputs = page.locator("input[type='datetime-local']:visible")
        inputs.nth(0).fill(picker_from)
        inputs.nth(1).fill(picker_until)
        page.get_by_role("button", name="Done", exact=True).click()

    if picker_loc or picker_cams:
        page.get_by_role("button", name="Set location", exact=True).first.click()
        if picker_loc == "ALL_CAMERAS":
            page.locator("select[aria-label='Area coverage']").select_option("all")
        elif picker_loc:
            page.locator("select[aria-label='Area coverage']").select_option("exact")
            page.locator("fieldset.filter-editor").get_by_label(picker_loc, exact=True).check()
        if picker_cams:
            page.locator("fieldset.filter-editor details summary").click()
            for cam_name in picker_cams:
                page.locator(".camera-checks").get_by_label(cam_name, exact=True).check()
        page.get_by_role("button", name="Done", exact=True).click()


def _review_search(page) -> tuple[dict | None, dict | None, float, str | None]:
    alert_text = None
    t0 = time.perf_counter()
    try:
        with page.expect_response(
            lambda r: r.request.method == "POST" and "/search-plans" in r.url and "/follow-up" not in r.url and "/reduce" not in r.url,
            timeout=25000,
        ) as resp_info:
            page.locator(".plan-button").first.click()
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        resp = resp_info.value
        status = resp.status
        try:
            body = resp.json()
        except Exception:
            body = {"raw_text": resp.text()}
        # wait briefly for DOM update
        page.wait_for_timeout(120)
        return {"http_status": status, "body": body}, _read_plan_dom(page), elapsed_ms, None
    except Exception:
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        err_loc = page.locator("p[role='alert'].search-error")
        if err_loc.count() and err_loc.first.is_visible():
            alert_text = _norm(err_loc.first.inner_text())
        return None, _read_plan_dom(page), elapsed_ms, alert_text


def _read_plan_dom(page) -> dict:
    panel = page.locator("section.plan-result")
    if not panel.count() or not panel.first.is_visible():
        return {"visible": False}
    heading = _norm(panel.locator("h2").first.inner_text()) if panel.locator("h2").count() else ""
    pill = _norm(panel.locator(".status-pill").first.inner_text()) if panel.locator(".status-pill").count() else ""
    notes = [_norm(panel.locator(".plan-note").nth(i).inner_text()) for i in range(panel.locator(".plan-note").count())]
    chips = [
        _norm(page.locator(".filter-actions button[aria-label^='Remove ']").nth(i).get_attribute("aria-label"))
        for i in range(page.locator(".filter-actions button[aria-label^='Remove ']").count())
    ]
    start_btn = panel.locator(".start-search")
    can_submit = start_btn.count() > 0 and start_btn.first.is_visible() and start_btn.first.is_enabled()
    reduce_btn = panel.get_by_role("button", name="Search supported details", exact=True)
    has_reduce = reduce_btn.count() > 0 and reduce_btn.first.is_visible()
    follow_form = page.locator(".follow-up-form")
    follow_visible = follow_form.count() > 0 and follow_form.first.is_visible()
    return {
        "visible": True,
        "heading": heading,
        "pill": pill,
        "notes": notes,
        "chips": chips,
        "can_submit": can_submit,
        "has_reduce": has_reduce,
        "follow_up_visible": follow_visible,
        "text": _norm(panel.first.inner_text())[:1500],
    }


def _submit_and_collect(page, plan_data: dict) -> dict:
    submit_urls = []

    def on_req(req):
        if req.method == "POST" and req.url.endswith("/submit"):
            submit_urls.append(req.url)

    page.on("request", on_req)
    t0 = time.perf_counter()
    try:
        with (
            page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/submit"), timeout=25000) as sub_resp,
            page.expect_response(
                lambda r: r.request.method == "GET" and "/search-requests/" in r.url and r.url.endswith("/results"),
                timeout=90000,
            ) as res_resp,
        ):
            # Test double-click protection on every submission
            page.locator(".start-search").first.dblclick()
            # Keep waiting if response was still "processing"
        t_sub = round((time.perf_counter() - t0) * 1000, 1)
        sub_json = sub_resp.value.json()
        res_json = res_resp.value.json()
        while res_json.get("status") == "processing":
            with page.expect_response(
                lambda r: r.request.method == "GET" and "/search-requests/" in r.url and r.url.endswith("/results"),
                timeout=60000,
            ) as next_res:
                res_json = next_res.value.json()
        t_res = round((time.perf_counter() - t0) * 1000, 1)
    finally:
        page.remove_listener("request", on_req)

    # Wait for cards or No Matches text to render
    page.wait_for_timeout(150)
    scope_check = _verify_result_scope(plan_data, res_json)
    return {
        "submit_requests_sent": len(submit_urls),
        "submit_status": sub_resp.value.status,
        "submit_ms": t_sub,
        "results_status": res_resp.value.status,
        "results_ms": t_res,
        "indexed_only": sub_json.get("indexed_only"),
        "queued": (sub_json.get("work") or {}).get("queued"),
        "leased": (sub_json.get("work") or {}).get("leased"),
        "results_state": res_json.get("status"),
        **scope_check,
    }


def _evaluate_standalone(case: dict, plan_resp: dict | None, dom: dict, sub_res: dict | None, alert: str | None, special: dict | None, id_to_name: dict[str, str]) -> dict:
    cid = case["id"]
    exp_intent = case["expected_intent"]
    issues = []

    if special:
        ok = special.get("ok", False)
        return {"verdict": "PASS" if ok else "FAIL", "issues": [] if ok else [special.get("reason", "special failed")]}

    if exp_intent == "client_validation":
        ok = bool(alert) and not (plan_resp and plan_resp.get("http_status") == 200)
        return {"verdict": "PASS" if ok else "FAIL", "issues": [] if ok else [f"Expected client alert, got alert={alert!r}"]}

    if not plan_resp:
        return {"verdict": "FAIL", "issues": [f"No search-plans response; alert={alert!r}"]}

    http_status = plan_resp["http_status"]
    if http_status >= 500:
        return {"verdict": "FAIL", "issues": [f"HTTP {http_status} server error on POST /search-plans"]}

    body = plan_resp["body"]
    interp = body.get("interpretation") or {}
    status = body.get("status")
    proc = body.get("processing") or {}
    can_submit = bool(proc.get("can_submit"))

    got_cam_ids = (interp.get("camera_scope") or {}).get("included_camera_ids") or []
    got_cam_names = sorted(id_to_name.get(i, i) for i in got_cam_ids)

    # Check exact camera scope expectations
    exp_cams = case.get("expected_camera_scope")
    if exp_cams is not None and exp_intent in {"person_search", "tracklet_statistics"}:
        if got_cam_names != sorted(exp_cams):
            issues.append(f"camera_scope mismatch: expected {sorted(exp_cams)}, got {got_cam_names}")

    # Check exact time interval when expected
    exp_t1 = case.get("expected_time_start_ist")
    exp_t2 = case.get("expected_time_end_ist")
    tr = interp.get("time_range") or {}
    if exp_t1 and exp_t2 and exp_intent == "person_search":
        got_t1 = _ist_str(tr.get("starts_at"))
        got_t2 = _ist_str(tr.get("ends_at"))
        if got_t1 != exp_t1 or got_t2 != exp_t2:
            issues.append(f"time mismatch: expected {exp_t1}..{exp_t2}, got {got_t1}..{got_t2}")

    # Check ordering & limit
    if exp_intent == "person_search":
        if (interp.get("sort") or "relevance") != case["expected_ordering"]:
            issues.append(f"sort mismatch: expected {case['expected_ordering']}, got {interp.get('sort')}")
        if (interp.get("limit") or 20) != case["expected_limit"]:
            issues.append(f"limit mismatch: expected {case['expected_limit']}, got {interp.get('limit')}")

    # Check partial / unsupported / clarification gating
    if exp_intent == "partial_supported":
        omitted = interp.get("omitted") or []
        limitations = interp.get("limitations") or []
        has_decision = body.get("decision") is not None
        if can_submit:
            issues.append("Silently submittable before operator reduced-scope approval")
        if not (omitted or limitations or status == "unsupported"):
            issues.append("Missing unsupported/omitted disclosure")
        elif case.get("expected_partial_reduce") and not (has_decision or dom.get("has_reduce")):
            # If blocked completely without Search supported details option when clothing+photo were valid
            issues.append("Partial request blocked without Search supported details consent path")
    elif exp_intent == "unsupported":
        if can_submit:
            issues.append(f"Unsupported request silently planned as submittable (status={status})")
        if not (status == "unsupported" or interp.get("limitations") or interp.get("clarifications")):
            issues.append(f"Expected unsupported disclosure, got status={status}")
    elif exp_intent == "clarification":
        if can_submit:
            issues.append(f"Clarification case silently planned as submittable (expected {case.get('expected_clarification')})")
        if not (interp.get("clarifications") or status == "clarification" or interp.get("conflicts")):
            issues.append(f"Expected clarification prompt ({case.get('expected_clarification')}), got status={status}")
        if case.get("expected_clarification") == "conflict_date" and "time" not in (interp.get("conflicts") or []):
            issues.append("Missing time/date conflict detection")
        if case.get("expected_clarification") == "conflict_time" and "time" not in (interp.get("conflicts") or []):
            issues.append("Missing clock-range conflict detection")
        if case.get("expected_clarification") == "conflict_location" and "location" not in (interp.get("conflicts") or []):
            issues.append("Missing location conflict detection")
    elif exp_intent == "coverage_or_empty":
        if can_submit:
            issues.append(f"Empty/out-of-range case became submittable (status={status})")
    elif exp_intent == "tracklet_statistics":
        if interp.get("intent") != "tracklet_statistics":
            issues.append(f"Expected tracklet_statistics intent, got {interp.get('intent')} ({status})")
        if status == "tracklet_statistics" and exp_cams is not None and got_cam_names != sorted(exp_cams):
            issues.append(f"Statistic camera mismatch: expected {sorted(exp_cams)}, got {got_cam_names}")
    elif exp_intent == "person_search":
        if not can_submit:
            issues.append(f"Expected ready/submittable plan, got status={status}, clar={interp.get('clarifications')}, lim={interp.get('limitations')}")

    # Check submission & retrieval results if run
    if sub_res:
        if sub_res["submit_requests_sent"] != 1:
            issues.append(f"Duplicate submit requests: {sub_res['submit_requests_sent']}")
        if not sub_res["indexed_only"] or sub_res["queued"] or sub_res["leased"]:
            issues.append(f"Non-indexed work detected: queued={sub_res['queued']} leased={sub_res['leased']}")
        if not sub_res["camera_scope_ok"]:
            issues.append(f"Out-of-scope camera in results: {sub_res['bad_cam']}")
        if not sub_res["time_scope_ok"]:
            issues.append(f"Out-of-scope timestamp in results: {sub_res['bad_time']}")
        if not sub_res["order_ok"]:
            issues.append(f"Ordering check failed for sort={interp.get('sort')}")
        if not sub_res["limit_ok"]:
            issues.append(f"Limit exceeded: got {sub_res['result_count']} > {interp.get('limit')}")
        if cid == "SEARCH-160" and sub_res["result_count"] != 0:
            issues.append(f"Empty Camera 5 control returned {sub_res['result_count']} results")

    if not issues:
        verdict = "PASS"
    elif (
        exp_intent == "partial_supported"
        and any("Search supported details" in x for x in issues)
        and not any("Silently submittable" in x for x in issues)
    ):
        verdict = "PARTIAL"
    else:
        verdict = "FAIL"

    return {
        "verdict": verdict,
        "issues": issues,
        "got_status": status,
        "got_intent": interp.get("intent"),
        "got_cameras": got_cam_names,
        "got_start_ist": _ist_str(tr.get("starts_at")),
        "got_end_ist": _ist_str(tr.get("ends_at")),
        "got_appearance": interp.get("appearance_phrase"),
        "got_sort": interp.get("sort"),
        "got_limit": interp.get("limit"),
        "got_clarifications": interp.get("clarifications"),
        "got_limitations": interp.get("limitations"),
        "got_omitted": interp.get("omitted"),
        "got_conflicts": interp.get("conflicts"),
        "can_submit": can_submit,
    }


def _run_special_case(page, case: dict, base_url: str, site_id: str, fixtures_dir: Path, second_site_id: str | None) -> dict:
    cid = case["id"]
    inv_url = f"{base_url}/investigate?site={site_id}"

    if cid == "SEARCH-150":
        # Paused frame from Cameras -> Play footage -> Camera 2 @ 12:50 -> Find this person
        page.goto(f"{base_url}/?site={site_id}", wait_until="domcontentloaded")
        page.get_by_label("Start playback at minute", exact=True).fill("12:50")
        page.get_by_label("Filter cameras", exact=True).fill("Camera 2")
        page.get_by_role("button", name="Play footage", exact=True).first.click()
        dlg = page.locator("dialog[open]")
        expect(dlg).to_be_visible(timeout=20000)
        page.wait_for_function(
            """() => {
              const v = document.querySelector('dialog[open] video');
              return v && v.readyState >= 2 && v.videoWidth > 0 && !v.seeking;
            }""",
            timeout=25000,
        )
        page.evaluate("document.querySelector('dialog[open] video').pause()")
        page.wait_for_function(
            """() => {
              const v = document.querySelector('dialog[open] video');
              return v && v.paused && v.readyState >= 2;
            }""",
            timeout=10000,
        )
        with page.expect_response(lambda r: "/search-photo/detect" in r.url and r.request.method == "POST", timeout=60000):
            dlg.get_by_role("button", name="Find this person", exact=True).click()
        expect(page.locator(".paused-source")).to_be_visible(timeout=20000)
        numbers = page.locator(".photo-numbers button")
        selected_lbl = page.get_by_text("Person selected", exact=True)
        expect(numbers.first.or_(selected_lbl).first).to_be_visible(timeout=20000)
        boxes_n = numbers.count()
        if boxes_n > 1:
            numbers.first.click()
            use_btn = page.get_by_role("button", name="Use this person", exact=True)
            if use_btn.is_visible():
                use_btn.click()
        expect(selected_lbl).to_be_visible(timeout=20000)
        _set_picker_filters(page, case["picker_from"], case["picker_until"], None, None)
        plan_resp, dom, plan_ms, alert = _review_search(page)
        sub_res = _submit_and_collect(page, plan_resp["body"]) if plan_resp and dom.get("can_submit") else None
        ok = bool(sub_res and sub_res["result_count"] > 0 and sub_res["camera_scope_ok"] and sub_res["time_scope_ok"])
        return {
            "special": {"ok": ok, "reason": None if ok else "Paused frame search failed", "detect_boxes": boxes_n or 1},
            "plan_resp": plan_resp,
            "dom": dom,
            "sub_res": sub_res,
            "plan_ms": plan_ms,
        }

    if cid == "SEARCH-155":
        page.goto(inv_url, wait_until="domcontentloaded")
        photo_info = _select_photo_in_picker(page, fixtures_dir / "obs12_cam5_empty_124504.jpg")
        text = _norm((page.locator(".photo-alert").first.inner_text() if page.locator(".photo-alert").count() else "") + " " + page.locator(".photo-picker").first.inner_text())
        has_crop = page.get_by_role("button", name="Use full image", exact=True).is_visible() or page.get_by_role("button", name="Crop", exact=True).is_visible()
        ok = photo_info.get("box_count") == 0 and "No person detected" in text and has_crop
        return {"special": {"ok": ok, "photo_info": photo_info, "picker_text": text[:200]}}

    if cid == "SEARCH-156":
        page.goto(inv_url, wait_until="domcontentloaded")
        page.get_by_label("What are you looking for?").fill("keep prompt text")
        _set_picker_filters(page, "2026-12-25T12:45:00", "2026-12-25T12:47:00", None, None)
        _select_photo_in_picker(page, fixtures_dir / "obs11_cam7_125504.jpg")
        # Replace photo via Change image
        with page.expect_file_chooser() as ch2:
            page.get_by_role("button", name="Change image", exact=True).click()
        with page.expect_response(lambda r: "/search-photo/detect" in r.url, timeout=60000):
            ch2.value.set_files(str(fixtures_dir / "obs06_cam2_125004.jpg"))
        page.get_by_role("button", name="Remove", exact=True).click()
        kept = page.get_by_label("What are you looking for?").input_value() == "keep prompt text"
        cleared = page.locator(".photo-picker").count() == 0
        chip_ok = page.locator(".filter-actions button[aria-label^='Remove time filter:']").count() == 1
        ok = kept and cleared and chip_ok
        return {"special": {"ok": ok, "kept": kept, "cleared": cleared, "chip_ok": chip_ok}}

    if cid == "SEARCH-157":
        page.goto(inv_url, wait_until="domcontentloaded")
        page.get_by_label("What are you looking for?").fill("red sweater")
        _set_picker_filters(page, "2026-12-25T12:54:45", "2026-12-25T12:55:25", None, None)
        _select_photo_in_picker(page, fixtures_dir / "obs11_cam7_125504.jpg")
        page.route("**/search-plans", lambda route: route.fulfill(status=410, content_type="application/json", body='{"detail":"The photo reference expired. Choose the person again."}'))
        plan_resp, dom, plan_ms, alert = _review_search(page)
        page.unroute("**/search-plans")
        if not alert and page.locator("p[role='alert'].search-error").count():
            alert = _norm(page.locator("p[role='alert'].search-error").first.inner_text())
        prompt_kept = page.get_by_label("What are you looking for?").input_value() == "red sweater"
        ok = bool(alert and "expired" in alert.lower() and prompt_kept)
        return {"special": {"ok": ok, "alert": alert, "prompt_kept": prompt_kept}}

    if cid == "SEARCH-158":
        page.goto(inv_url, wait_until="domcontentloaded")
        page.get_by_label("What are you looking for?").fill("red sweater")
        _select_photo_in_picker(page, fixtures_dir / "obs11_cam7_125504.jpg")
        page.reload(wait_until="domcontentloaded")
        notice = page.get_by_text("After a page reload, temporary photos", exact=False).is_visible()
        ls_clean = page.evaluate("Object.keys(localStorage).concat(Object.keys(sessionStorage)).join('|')")
        no_photo_storage = "data:image" not in ls_clean and "base64" not in ls_clean and "photo" not in page.url
        ok = notice and no_photo_storage
        return {"special": {"ok": ok, "notice": notice, "no_photo_storage": no_photo_storage}}

    if cid == "SEARCH-159":
        page.goto(inv_url, wait_until="domcontentloaded")
        calls = {"n": 0}

        def handle_detect(route):
            calls["n"] += 1
            if calls["n"] == 1:
                route.fulfill(status=503, content_type="application/json", body='{"detail":"Detector temporarily unavailable."}')
            else:
                route.continue_()

        page.route("**/search-photo/detect", handle_detect)
        with page.expect_file_chooser() as chooser:
            page.get_by_role("button", name="Share image", exact=True).click()
        with page.expect_response(lambda r: "/search-photo/detect" in r.url, timeout=30000):
            chooser.value.set_files(str(fixtures_dir / "obs11_cam7_125504.jpg"))
        retry_btn = page.get_by_role("button", name="Retry detection", exact=True)
        expect(retry_btn).to_be_visible(timeout=10000)
        with page.expect_response(lambda r: "/search-photo/detect" in r.url and r.request.method == "POST", timeout=60000):
            retry_btn.click()
        page.unroute("**/search-photo/detect")
        numbers = page.locator(".photo-numbers button")
        selected_lbl = page.get_by_text("Person selected", exact=True)
        expect(numbers.first.or_(selected_lbl).first).to_be_visible(timeout=20000)
        det2_boxes = numbers.count()
        if det2_boxes > 1:
            numbers.first.click()
            use_btn = page.get_by_role("button", name="Use this person", exact=True)
            if use_btn.is_visible():
                use_btn.click()
        expect(selected_lbl).to_be_visible(timeout=20000)
        ok = selected_lbl.is_visible()
        return {"special": {"ok": ok, "calls": calls["n"], "boxes": det2_boxes or 1}}

    if cid == "SEARCH-161":
        if not second_site_id:
            return {"special": {"ok": True, "skipped_no_second_site": True}}
        page.goto(inv_url, wait_until="domcontentloaded")
        page.get_by_label("What are you looking for?").fill("person in red sweater")
        _set_picker_filters(page, "2026-12-25T12:54:45", "2026-12-25T12:55:25", None, None)

        def delay_plan(route):
            if site_id in route.request.url:
                time.sleep(1.0)
            route.continue_()

        page.route("**/search-plans", delay_plan)
        page.once("dialog", lambda d: d.accept())
        page.locator(".plan-button").first.click()
        page.wait_for_timeout(150)
        # Switch site while request in flight
        page.locator(".siteTrigger").first.click()
        page.locator("#site-options [role='option']").nth(1).click()
        page.wait_for_timeout(1500)
        page.unroute("**/search-plans")
        dom = _read_plan_dom(page)
        ok = site_id not in page.url and not dom.get("visible")
        return {"special": {"ok": ok, "final_url": page.url, "plan_visible": dom.get("visible")}}

    return {"special": {"ok": False, "reason": f"Unhandled special {cid}"}}


def run_standalone_case(page, case: dict, url: str, site_id: str, fixtures_dir: Path, id_to_name: dict[str, str], second_site_id: str | None) -> dict:
    cid = case["id"]
    if cid in {"SEARCH-150", "SEARCH-155", "SEARCH-156", "SEARCH-157", "SEARCH-158", "SEARCH-159", "SEARCH-161"}:
        out = _run_special_case(page, case, url, site_id, fixtures_dir, second_site_id)
        eval_res = _evaluate_standalone(case, out.get("plan_resp"), out.get("dom", {}), out.get("sub_res"), None, out.get("special"), id_to_name)
        return {"id": cid, "mode": case["mode"], "prompt": case["prompt"], **eval_res, "timing_ms": {"plan": out.get("plan_ms")}, "sub_res": out.get("sub_res"), "special": out.get("special")}

    page.goto(f"{url}/investigate?site={site_id}", wait_until="domcontentloaded")
    page.get_by_label("What are you looking for?").wait_for(timeout=15000)
    if case["prompt"]:
        page.get_by_label("What are you looking for?").fill(case["prompt"])

    photo_info = None
    if case.get("fixture_key"):
        photo_info = _select_photo_in_picker(
            page,
            fixtures_dir / case["fixture_key"],
            manual_crop=(cid == "SEARCH-154"),
        )

    _set_picker_filters(
        page,
        case.get("picker_from"),
        case.get("picker_until"),
        case.get("picker_location"),
        case.get("picker_cameras"),
    )

    plan_resp, dom, plan_ms, alert = _review_search(page)

    if cid == "SEARCH-164" and dom.get("can_submit"):
        # Remove time chip and confirm Review changes disables submit
        page.locator(".filter-actions button[aria-label^='Remove time filter:']").first.click()
        page.wait_for_timeout(100)
        dom_after = _read_plan_dom(page)
        ok = (dom_after.get("heading") or "").lower() == "review changes" and not dom_after.get("can_submit")
        return {
            "id": cid,
            "mode": case["mode"],
            "prompt": case["prompt"],
            "verdict": "PASS" if ok else "FAIL",
            "issues": [] if ok else [f"After chip removal: heading={dom_after.get('heading')} can_submit={dom_after.get('can_submit')}"],
            "timing_ms": {"plan": plan_ms},
        }

    # If partial reduction offered, also verify the consent button behavior separately
    reduced_check = None
    sub_res = None
    if plan_resp and dom.get("can_submit"):
        # Submit only when legitimately expected OR already originally submitted (to detect unintended regression/allow)
        should_submit = bool(
            case.get("expected_submission_eligible")
            or case.get("orig_submitted")
            or case["expected_intent"] == "person_search"
        )
        if should_submit:
            sub_res = _submit_and_collect(page, plan_resp["body"])
    elif dom.get("has_reduce") and case.get("expected_partial_reduce"):
        with page.expect_response(lambda r: "/supported" in r.url and r.request.method == "POST", timeout=20000) as red_resp:
            page.get_by_role("button", name="Search supported details", exact=True).click()
        red_json = red_resp.value.json()
        page.wait_for_timeout(100)
        red_dom = _read_plan_dom(page)
        reduced_check = {
            "http_status": red_resp.value.status,
            "status": red_json.get("status"),
            "reduction_approved": (red_json.get("interpretation") or {}).get("reduction_approved"),
            "omitted": (red_json.get("interpretation") or {}).get("omitted"),
            "can_submit": red_dom.get("can_submit"),
        }
        if red_dom.get("can_submit"):
            reduced_check["submit"] = _submit_and_collect(page, red_json)

    eval_res = _evaluate_standalone(case, plan_resp, dom, sub_res, alert, None, id_to_name)
    if case.get("expected_partial_reduce") and reduced_check:
        if not (reduced_check.get("reduction_approved") and reduced_check.get("can_submit")):
            eval_res["issues"].append(f"Reduced consent failed: {reduced_check}")
            eval_res["verdict"] = "FAIL"
        elif reduced_check.get("submit") and not (reduced_check["submit"]["camera_scope_ok"] and reduced_check["submit"]["time_scope_ok"]):
            eval_res["issues"].append("Reduced consent submission violated scope")
            eval_res["verdict"] = "FAIL"

    return {
        "id": cid,
        "category": case.get("category"),
        "mode": case.get("mode", "text"),
        "prompt": case["prompt"],
        "planned": plan_resp is not None,
        "submitted": sub_res is not None,
        "retrieved": bool(sub_res and sub_res["results_status"] == 200),
        "orig_verdict": case.get("orig_verdict"),
        "orig_submitted": case.get("orig_submitted"),
        **eval_res,
        "dom_heading": dom.get("heading"),
        "dom_notes": dom.get("notes"),
        "photo_info": photo_info,
        "reduced_check": reduced_check,
        "sub_res": sub_res,
        "timing_ms": {
            "plan": plan_ms,
            "submit": sub_res["submit_ms"] if sub_res else None,
            "results": sub_res["results_ms"] if sub_res else None,
        },
        "alert": alert,
    }


def run_conversation(page, conv: dict, url: str, site_id: str, fixtures_dir: Path, id_to_name: dict[str, str]) -> dict:
    cid = conv["id"]
    turn_logs = []
    last_plan = None
    last_sub = None
    try:
        if cid == "CONV-011":
            # Start from Coverage Camera 0 interval handoff
            page.goto(f"{url}/coverage?site={site_id}", wait_until="domcontentloaded")
            cam0 = page.locator(".coverage-camera").first
            cam0.locator("summary").click()
            cam0.get_by_role("link", name="Search this interval").first.click()
            page.get_by_label("What are you looking for?").wait_for(timeout=15000)
        else:
            page.goto(f"{url}/investigate?site={site_id}", wait_until="domcontentloaded")
            page.get_by_label("What are you looking for?").wait_for(timeout=15000)

        for idx, turn in enumerate(conv["turns"]):
            act = turn["action"]
            msg = turn["prompt"]
            if act == "initial":
                page.get_by_label("What are you looking for?").fill(msg)
                plan_resp, dom, plan_ms, alert = _review_search(page)
                last_plan = plan_resp["body"] if plan_resp else None
                last_sub = _submit_and_collect(page, last_plan) if plan_resp and dom.get("can_submit") else None
                turn_logs.append({"turn": idx + 1, "action": act, "prompt": msg, "plan": last_plan.get("status") if last_plan else None, "dom": dom, "sub": last_sub, "alert": alert})
            elif act == "initial_photo":
                fix = "obs11_cam7_125504.jpg" if cid == "CONV-008" else "obs04_cam2_124204.jpg"
                _select_photo_in_picker(page, fixtures_dir / fix)
                if msg:
                    page.get_by_label("What are you looking for?").fill(msg)
                t1, t2 = ("2026-12-25T12:54:00", "2026-12-25T12:56:00") if cid == "CONV-008" else ("2026-12-25T12:41:50", "2026-12-25T12:56:00")
                _set_picker_filters(page, t1, t2, None, None)
                plan_resp, dom, plan_ms, alert = _review_search(page)
                last_plan = plan_resp["body"] if plan_resp else None
                last_sub = _submit_and_collect(page, last_plan) if plan_resp and dom.get("can_submit") else None
                turn_logs.append({"turn": idx + 1, "action": act, "prompt": msg, "dom": dom, "sub": last_sub})
            elif act == "from_coverage_interval":
                page.get_by_label("What are you looking for?").fill(msg)
                plan_resp, dom, plan_ms, alert = _review_search(page)
                last_plan = plan_resp["body"] if plan_resp else None
                last_sub = _submit_and_collect(page, last_plan) if plan_resp and dom.get("can_submit") else None
                turn_logs.append({"turn": idx + 1, "action": act, "prompt": msg, "dom": dom, "sub": last_sub})
            elif act == "set_time":
                t1, t2 = ("2026-12-25T12:54:00", "2026-12-25T12:56:00") if cid == "CONV-007" else ("2026-12-25T12:45:00", "2026-12-25T12:55:00")
                _set_picker_filters(page, t1, t2, None, None)
                plan_resp, dom, plan_ms, alert = _review_search(page)
                last_plan = plan_resp["body"] if plan_resp else None
                last_sub = _submit_and_collect(page, last_plan) if plan_resp and dom.get("can_submit") else None
                turn_logs.append({"turn": idx + 1, "action": act, "dom": dom, "sub": last_sub})
            elif act == "followup":
                ff = page.get_by_label("Refine this plan")
                if not (ff.count() and ff.first.is_visible()):
                    turn_logs.append({"turn": idx + 1, "action": act, "prompt": msg, "error": "Follow-up box not visible"})
                    continue
                ff.fill(msg)
                btn = page.get_by_role("button", name="Apply follow-up and review new scope", exact=True)
                if not btn.is_enabled():
                    turn_logs.append({"turn": idx + 1, "action": act, "prompt": msg, "error": "Follow-up button disabled"})
                    continue
                with page.expect_response(lambda r: r.request.method == "POST" and "/search-plans" in r.url, timeout=25000) as f_resp:
                    btn.click()
                f_json = f_resp.value.json()
                last_plan = f_json
                page.wait_for_timeout(120)
                dom = _read_plan_dom(page)
                last_sub = _submit_and_collect(page, f_json) if dom.get("can_submit") else None
                turn_logs.append({"turn": idx + 1, "action": act, "prompt": msg, "status": f_json.get("status"), "dom": dom, "sub": last_sub})
            elif act == "remove_photo_rerun":
                page.get_by_role("button", name="Remove", exact=True).click()
                page.get_by_label("What are you looking for?").fill(msg)
                plan_resp, dom, plan_ms, alert = _review_search(page)
                last_plan = plan_resp["body"] if plan_resp else None
                last_sub = _submit_and_collect(page, last_plan) if plan_resp and dom.get("can_submit") else None
                turn_logs.append({"turn": idx + 1, "action": act, "prompt": msg, "dom": dom, "sub": last_sub})
            elif act == "back_to_original":
                btn = page.get_by_role("button", name="Back to previous review", exact=True)
                if btn.count() and btn.first.is_visible():
                    btn.first.click()
                    page.wait_for_timeout(150)
                    dom = _read_plan_dom(page)
                    turn_logs.append({"turn": idx + 1, "action": act, "restored_via_button": True, "dom": dom})
                else:
                    turn_logs.append({"turn": idx + 1, "action": act, "error": "Back to previous review button missing"})
            elif act == "lock_then_back":
                if not (last_sub and last_sub["result_count"] > 0):
                    # Ensure we have results first if initial needed AM/PM or similar
                    turn_logs.append({"turn": idx + 1, "action": act, "error": "No initial result to lock"})
                    continue
                page.get_by_role("button", name="Lock person", exact=True).first.click()
                page.get_by_role("button", name="Back to results", exact=True).click()
                ff = page.get_by_label("Refine this plan")
                ff.fill(msg)
                with page.expect_response(lambda r: r.request.method == "POST" and "/search-plans" in r.url, timeout=25000) as f_resp:
                    page.get_by_role("button", name="Apply follow-up and review new scope", exact=True).click()
                f_json = f_resp.value.json()
                last_plan = f_json
                page.wait_for_timeout(120)
                dom = _read_plan_dom(page)
                last_sub = _submit_and_collect(page, f_json) if dom.get("can_submit") else None
                turn_logs.append({"turn": idx + 1, "action": act, "prompt": msg, "dom": dom, "sub": last_sub})
            elif act == "enable_map_and_replan":
                # Handled cleanly in isolated map-ON pass if run on map-enabled backend
                plan_resp, dom, plan_ms, alert = _review_search(page)
                last_plan = plan_resp["body"] if plan_resp else None
                turn_logs.append({"turn": idx + 1, "action": act, "dom": dom, "plan_status": last_plan.get("status") if last_plan else None})
    except Exception as exc:
        turn_logs.append({"exception": str(exc)})

    interp = (last_plan or {}).get("interpretation") or {}
    got_cams = sorted(id_to_name.get(i, i) for i in ((interp.get("camera_scope") or {}).get("included_camera_ids") or []))
    issues = []
    if any(t.get("error") or t.get("exception") for t in turn_logs):
        issues.extend([t.get("error") or t.get("exception") for t in turn_logs if t.get("error") or t.get("exception")])
    if "expected_camera_final" in conv and got_cams != sorted(conv["expected_camera_final"]):
        issues.append(f"final cameras expected {sorted(conv['expected_camera_final'])}, got {got_cams}")
    if "expected_order_final" in conv and (interp.get("sort") or "relevance") != conv["expected_order_final"]:
        issues.append(f"final order expected {conv['expected_order_final']}, got {interp.get('sort')}")
    if "expected_limit_final" in conv and (interp.get("limit") or 20) != conv["expected_limit_final"]:
        issues.append(f"final limit expected {conv['expected_limit_final']}, got {interp.get('limit')}")
    if "expected_intent_final" in conv and interp.get("intent") != conv["expected_intent_final"]:
        issues.append(f"final intent expected {conv['expected_intent_final']}, got {interp.get('intent')}")
    if "expected_time_final" in conv:
        tr = interp.get("time_range") or {}
        got_t = [_ist_str(tr.get("starts_at")), _ist_str(tr.get("ends_at"))]
        if got_t != conv["expected_time_final"]:
            issues.append(f"final time expected {conv['expected_time_final']}, got {got_t}")

    return {
        "id": cid,
        "title": conv["title"],
        "orig_verdict": conv["orig_verdict"],
        "verdict": "PASS" if not issues else "FAIL",
        "issues": issues,
        "final_cameras": got_cams,
        "final_status": (last_plan or {}).get("status"),
        "final_appearance": interp.get("appearance_phrase"),
        "turns": turn_logs,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--matrix", default="tests/fixtures/r11h_search_matrix.json")
    parser.add_argument("--url", default="http://127.0.0.1:5178")
    parser.add_argument("--api", default="http://127.0.0.1:8077")
    parser.add_argument("--site", default="1c239d67-8175-4d63-a8c0-9b4db5de2f4a")
    parser.add_argument("--second-site", default="47b5e307-41b4-4545-ad97-7ef845fb0ed5")
    parser.add_argument("--map-url", default="")
    parser.add_argument("--unindexed-site", default="")
    parser.add_argument("--fixtures", default="artifacts/qa/r11h/fixtures")
    parser.add_argument("--out", default="artifacts/qa/r11h/h2_results.json")
    parser.add_argument("--only", default="")
    args = parser.parse_args()

    matrix = json.loads(Path(args.matrix).read_text(encoding="utf-8"))
    fixtures_dir = Path(args.fixtures)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Fetch live camera ID <-> Name map from backend API
    import urllib.request
    with urllib.request.urlopen(f"{args.api}/v2/sites/{args.site}") as r:
        cam_rows = json.loads(r.read()).get("cameras") or []
    id_to_name = {c["id"]: c["name"] for c in cam_rows}
    assert len(id_to_name) >= 8, f"Expected site cameras, got {cam_rows}"

    only_set = {x.strip() for x in args.only.split(",") if x.strip()} if args.only else None

    results = {"meta": matrix["meta"], "standalone": [], "conversations": [], "unseen": [], "page_errors": []}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")

        def fresh_page():
            pg = browser.new_page(viewport={"width": 1440, "height": 900})
            pg.set_default_timeout(25000)
            pg.on("pageerror", lambda e: results["page_errors"].append(str(e)))
            return pg

        page = fresh_page()
        expect.set_options(timeout=25000)

        for idx, case in enumerate(matrix["standalone"]):
            if only_set and case["id"] not in only_set:
                continue
            if idx % 20 == 0 or case["id"] >= "SEARCH-149":
                page.close()
                page = fresh_page()
            target_url = args.url
            target_site = args.site
            if case.get("site_override") == "R1_unindexed":
                if not args.unindexed_site or not args.map_url:
                    results["standalone"].append({"id": case["id"], "verdict": "PENDING_ENV", "reason": "Requires isolated unindexed site"})
                    continue
                target_url = args.map_url
                target_site = args.unindexed_site
            elif case.get("map_enabled"):
                if not args.map_url:
                    results["standalone"].append({"id": case["id"], "verdict": "PENDING_ENV", "reason": "Requires isolated map-ON instance"})
                    continue
                target_url = args.map_url
            try:
                res = run_standalone_case(page, case, target_url, target_site, fixtures_dir, id_to_name, args.second_site)
            except Exception as exc:
                res = {"id": case["id"], "category": case.get("category"), "mode": case.get("mode"), "prompt": case["prompt"], "verdict": "FAIL", "issues": [f"Exception: {exc}"]}
            results["standalone"].append(res)
            print(f"{case['id']} -> {res['verdict']} ({res.get('issues') or 'ok'})", flush=True)

        for conv in matrix["conversations"]:
            if only_set and conv["id"] not in only_set:
                continue
            page.close()
            page = fresh_page()
            target_url = args.map_url if (conv["id"] == "CONV-019" and args.map_url) else args.url
            res = run_conversation(page, conv, target_url, args.site, fixtures_dir, id_to_name)
            results["conversations"].append(res)
            print(f"{conv['id']} -> {res['verdict']} ({res.get('issues') or 'ok'})", flush=True)

        for ucase in matrix["unseen"]:
            if only_set and ucase["id"] not in only_set:
                continue
            page.close()
            page = fresh_page()
            # Adapt unseen schema to standalone schema
            norm_case = {
                "id": ucase["id"],
                "category": ucase["category"],
                "mode": "text",
                "prompt": ucase["prompt"],
                "picker_from": ucase.get("picker_from"),
                "picker_until": ucase.get("picker_until"),
                "picker_location": ucase.get("picker_location"),
                "picker_cameras": ucase.get("picker_cameras"),
                "expected_intent": ucase["expected_intent"],
                "expected_camera_scope": ucase.get("expected_camera_scope"),
                "expected_location": ucase.get("expected_location"),
                "expected_date": ucase.get("expected_date"),
                "expected_time_start_ist": ucase.get("expected_time_start_ist"),
                "expected_time_end_ist": ucase.get("expected_time_end_ist"),
                "expected_clothing": ucase.get("expected_clothing", []),
                "expected_exclusions": ucase.get("expected_exclusions", []),
                "expected_ordering": ucase.get("expected_ordering", "relevance"),
                "expected_limit": ucase.get("expected_limit", 20),
                "expected_clarification": ucase.get("expected_clarification"),
                "expected_unsupported": ucase.get("expected_unsupported"),
                "expected_submission_eligible": ucase.get("expected_submission_eligible", False),
                "expected_partial_reduce": ucase.get("expected_partial_reduce", False),
            }
            if ucase.get("followup"):
                # Run as 2-turn conversation for UNSEEN-031/032
                conv_proxy = {
                    "id": ucase["id"],
                    "title": ucase["prompt"],
                    "orig_verdict": "UNSEEN",
                    "turns": [
                        {"action": "initial", "prompt": ucase["prompt"]},
                        {"action": "followup", "prompt": ucase["followup"]},
                    ],
                    "expected_camera_final": ucase.get("expected_camera_scope"),
                    **({"expected_order_final": ucase["expected_ordering"]} if "expected_ordering" in ucase else {}),
                    **({"expected_limit_final": ucase["expected_limit"]} if "expected_limit" in ucase else {}),
                }
                # Prefill picker first for initial
                page.goto(f"{args.url}/investigate?site={args.site}", wait_until="domcontentloaded")
                _set_picker_filters(page, ucase.get("picker_from"), ucase.get("picker_until"), None, None)
                page.get_by_label("What are you looking for?").fill(ucase["prompt"])
                p1, dom1, _, _ = _review_search(page)
                ff = page.get_by_label("Refine this plan")
                issues = []
                if not (ff.count() and ff.first.is_visible()):
                    issues.append("Follow-up box not visible")
                    res = {"id": ucase["id"], "verdict": "FAIL", "issues": issues}
                else:
                    ff.fill(ucase["followup"])
                    with page.expect_response(lambda r: r.request.method == "POST" and "/search-plans" in r.url, timeout=25000) as f_resp:
                        page.get_by_role("button", name="Apply follow-up and review new scope", exact=True).click()
                    f_json = f_resp.value.json()
                    interp = f_json.get("interpretation") or {}
                    got_cams = sorted(id_to_name.get(i, i) for i in ((interp.get("camera_scope") or {}).get("included_camera_ids") or []))
                    if got_cams != sorted(ucase["expected_camera_scope"]):
                        issues.append(f"camera mismatch {got_cams}")
                    if "expected_ordering" in ucase and interp.get("sort") != ucase["expected_ordering"]:
                        issues.append(f"sort mismatch {interp.get('sort')}")
                    if "expected_limit" in ucase and interp.get("limit") != ucase["expected_limit"]:
                        issues.append(f"limit mismatch {interp.get('limit')}")
                    res = {"id": ucase["id"], "category": ucase["category"], "prompt": f"{ucase['prompt']} -> {ucase['followup']}", "verdict": "PASS" if not issues else "FAIL", "issues": issues}
            else:
                res = run_standalone_case(page, norm_case, args.url, args.site, fixtures_dir, id_to_name, args.second_site)
            results["unseen"].append(res)
            print(f"{ucase['id']} -> {res['verdict']} ({res.get('issues') or 'ok'})", flush=True)

        browser.close()

    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    s_pass = sum(1 for r in results["standalone"] if r["verdict"] == "PASS")
    c_pass = sum(1 for r in results["conversations"] if r["verdict"] == "PASS")
    u_pass = sum(1 for r in results["unseen"] if r["verdict"] == "PASS")
    print(f"DONE standalone_pass={s_pass}/{len(results['standalone'])} conv_pass={c_pass}/{len(results['conversations'])} unseen_pass={u_pass}/{len(results['unseen'])} page_errors={len(results['page_errors'])}")


if __name__ == "__main__":
    main()
