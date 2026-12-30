"""R11h H3 D-01 photo-search 24-attempt benchmark and reliability check.

Exercises 4 combinations x (3 genuine cold + 3 warm) = 24 trials through
the rendered browser UI against an isolated stack and real worker:
1. upload_image_only
2. upload_combined
3. paused_image_only
4. paused_combined

For genuine cold trials (--worker-cmd or default .venv-worker against --api),
starts a fresh worker process (cold YOLO + process state) and a fresh
Playwright browser context per cold trial.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def _wait_worker_polling(proc: subprocess.Popen, log_path: Path, timeout_s: float = 180.0) -> float:
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout_s:
        if proc.poll() is not None:
            raise RuntimeError(f"Worker exited early with code {proc.returncode}: {log_path.read_text(encoding='utf-8', errors='replace')[-500:]}")
        text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
        if "Polling archive API" in text:
            return round((time.perf_counter() - t0) * 1000, 1)
        time.sleep(0.2)
    raise TimeoutError("Timed out waiting for cold worker to enter poll loop")


def _run_one_trial(pw, url: str, site: str, mode: str, fixtures_dir: Path, worker_boot_ms: float | None, is_cold: bool) -> dict:
    browser = pw.chromium.launch(channel="msedge")
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    page.set_default_timeout(60000)
    expect.set_options(timeout=60000)

    http_503s = []
    failed_reqs = []
    page_errors = []

    def on_resp(r):
        if r.status == 503:
            http_503s.append({"url": r.url, "status": r.status})

    page.on("response", on_resp)
    page.on("requestfailed", lambda r: failed_reqs.append(f"{r.method} {r.url}: {r.failure}"))
    page.on("pageerror", lambda e: page_errors.append(str(e)))

    t_start = time.perf_counter()
    try:
        is_paused = mode.startswith("paused_")
        is_combined = mode.endswith("_combined")
        prompt_text = (
            ("white t-shirt blue jeans" if is_paused else "red sweater blue jeans")
            if is_combined
            else ""
        )

        # Stage 1: image acquisition & person detection
        if is_paused:
            page.goto(f"{url}/?site={site}", wait_until="domcontentloaded")
            page.get_by_label("Start playback at minute", exact=True).fill("12:50")
            page.get_by_label("Filter cameras", exact=True).fill("Camera 2")
            page.get_by_role("button", name="Play footage", exact=True).first.click()
            dlg = page.locator("dialog[open]")
            expect(dlg).to_be_visible(timeout=20000)
            t_vid0 = time.perf_counter()
            page.wait_for_function(
                """() => {
                  const v = document.querySelector('dialog[open] video');
                  return v && v.readyState >= 2 && v.videoWidth > 0 && !v.seeking;
                }""",
                timeout=30000,
            )
            page.evaluate("document.querySelector('dialog[open] video').pause()")
            page.wait_for_function(
                """() => {
                  const v = document.querySelector('dialog[open] video');
                  return v && v.paused && v.readyState >= 2;
                }""",
                timeout=10000,
            )
            video_ready_ms = round((time.perf_counter() - t_vid0) * 1000, 1)
            t_det0 = time.perf_counter()
            with page.expect_response(lambda r: "/search-photo/detect" in r.url and r.request.method == "POST", timeout=65000) as det_resp:
                dlg.get_by_role("button", name="Find this person", exact=True).click()
            detect_ms = round((time.perf_counter() - t_det0) * 1000, 1)
            submit_img_ms = detect_ms
        else:
            video_ready_ms = None
            page.goto(f"{url}/investigate?site={site}", wait_until="domcontentloaded")
            with page.expect_file_chooser() as ch:
                page.get_by_role("button", name="Share image", exact=True).click()
            t_det0 = time.perf_counter()
            with page.expect_response(lambda r: "/search-photo/detect" in r.url and r.request.method == "POST", timeout=65000) as det_resp:
                ch.value.set_files(str(fixtures_dir / "obs11_cam7_125504.jpg"))
            detect_ms = round((time.perf_counter() - t_det0) * 1000, 1)
            submit_img_ms = detect_ms

        det_status = det_resp.value.status
        if det_status == 503:
            retry_btn = page.get_by_role("button", name="Retry detection", exact=True)
            if retry_btn.count() and retry_btn.first.is_visible():
                t_r0 = time.perf_counter()
                with page.expect_response(lambda r: "/search-photo/detect" in r.url and r.request.method == "POST", timeout=65000) as det_resp2:
                    retry_btn.first.click()
                det_resp = det_resp2
                det_status = det_resp.value.status
                detect_ms = round((time.perf_counter() - t_r0) * 1000, 1)

        assert det_status == 200, f"Unexpected detect HTTP {det_status}"
        numbers = page.locator(".photo-numbers button")
        selected_lbl = page.get_by_text("Person selected", exact=True)
        expect(numbers.first.or_(selected_lbl).first).to_be_visible(timeout=20000)

        # Stage 2: selection
        t_sel0 = time.perf_counter()
        if numbers.count() > 1:
            page.get_by_role("button", name="Choose number 1", exact=True).click()
            use_btn = page.get_by_role("button", name="Use this person", exact=True)
            if use_btn.is_visible():
                with page.expect_response(lambda r: "/search-photo" in r.url and r.request.method == "PUT", timeout=30000):
                    use_btn.click()
        expect(selected_lbl).to_be_visible(timeout=20000)
        select_ms = round((time.perf_counter() - t_sel0) * 1000, 1)

        if prompt_text:
            page.get_by_label("What are you looking for?").fill(prompt_text)

        t1, t2 = ("2026-12-25T12:49:45", "2026-12-25T12:50:20") if is_paused else ("2026-12-25T12:54:45", "2026-12-25T12:55:25")
        page.get_by_role("button", name="Set date and time", exact=True).first.click()
        inputs = page.locator("input[type='datetime-local']:visible")
        inputs.nth(0).fill(t1)
        inputs.nth(1).fill(t2)
        page.get_by_role("button", name="Done", exact=True).click()

        # Stage 3: search planning
        t_plan0 = time.perf_counter()
        with page.expect_response(lambda r: r.request.method == "POST" and "/search-plans" in r.url, timeout=65000) as plan_resp:
            page.locator(".plan-button").first.click()
        plan_ms = round((time.perf_counter() - t_plan0) * 1000, 1)
        plan_json = plan_resp.value.json()
        assert plan_resp.value.status == 200 and plan_json.get("processing", {}).get("can_submit"), f"Plan not submittable: {plan_json}"

        # Stage 4: search submission & retrieval & render
        submit_reqs = []

        def count_sub(req):
            if req.method == "POST" and req.url.endswith("/submit"):
                submit_reqs.append(req.url)

        page.on("request", count_sub)
        t_sub0 = time.perf_counter()
        with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/submit"), timeout=30000) as sub_resp:
            page.locator(".start-search").first.dblclick()
        submit_ms = round((time.perf_counter() - t_sub0) * 1000, 1)
        assert sub_resp.value.status == 202 and len(submit_reqs) == 1

        t_ret0 = time.perf_counter()
        with page.expect_response(lambda r: "/search-requests/" in r.url and r.url.endswith("/results"), timeout=90000) as res_resp:
            pass
        res_json = res_resp.value.json()
        while res_json.get("status") == "processing":
            with page.expect_response(lambda r: "/search-requests/" in r.url and r.url.endswith("/results"), timeout=60000) as next_res:
                res_json = next_res.value.json()
        retrieval_ms = round((time.perf_counter() - t_ret0) * 1000, 1)

        t_ren0 = time.perf_counter()
        expect(page.locator(".match-card").first).to_be_visible(timeout=20000)
        render_ms = round((time.perf_counter() - t_ren0) * 1000, 1)
        total_ms = round((time.perf_counter() - t_start) * 1000, 1)

        return {
            "mode": mode,
            "temp": "cold" if is_cold else "warm",
            "ok": True,
            "worker_boot_ms": worker_boot_ms,
            "video_ready_ms": video_ready_ms,
            "image_submit_ms": submit_img_ms,
            "detect_ms": detect_ms,
            "select_ms": select_ms,
            "plan_ms": plan_ms,
            "submit_ms": submit_ms,
            "retrieval_ms": retrieval_ms,
            "render_ms": render_ms,
            "total_ms": total_ms,
            "result_count": len(res_json.get("results") or []),
            "http_503s": http_503s,
            "failed_reqs": failed_reqs,
            "page_errors": page_errors,
            "hang_over_60s": plan_ms > 60000,
        }
    except Exception as exc:
        return {
            "mode": mode,
            "temp": "cold" if is_cold else "warm",
            "ok": False,
            "error": str(exc),
            "http_503s": http_503s,
            "failed_reqs": failed_reqs,
            "page_errors": page_errors,
            "total_ms": round((time.perf_counter() - t_start) * 1000, 1),
        }
    finally:
        ctx.close()
        browser.close()


def _summarize(trials: list[dict]) -> dict:
    groups = {}
    for temp in ("cold", "warm"):
        sub = [t for t in trials if t["temp"] == temp and t.get("ok")]
        row = {"n": len(sub), "failures": len([t for t in trials if t["temp"] == temp and not t.get("ok")])}
        for k in ("worker_boot_ms", "detect_ms", "select_ms", "plan_ms", "submit_ms", "retrieval_ms", "render_ms", "total_ms"):
            vals = [t[k] for t in sub if t.get(k) is not None]
            if vals:
                row[k] = {
                    "n": len(vals),
                    "min": min(vals),
                    "median": round(statistics.median(vals), 1),
                    "max": max(vals),
                }
        groups[temp] = row
    return groups


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:5179")
    parser.add_argument("--api", default="http://127.0.0.1:8078")
    parser.add_argument("--site", default="1c239d67-8175-4d63-a8c0-9b4db5de2f4a")
    parser.add_argument("--fixtures", default="artifacts/qa/r11h/fixtures")
    parser.add_argument("--worker-python", default=r".venv-worker\Scripts\python.exe")
    parser.add_argument("--warm-only", action="store_true", help="Run 4x3 warm trials against an already-running worker on --api without spawning/restarting workers")
    parser.add_argument("--out", default="artifacts/qa/r11h/d01_24_results.json")
    args = parser.parse_args()

    fixtures_dir = Path(args.fixtures)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    modes = ["upload_image_only", "upload_combined", "paused_image_only", "paused_combined"]
    trials = []

    env = os.environ.copy()
    env["API_BASE_URL"] = args.api
    env["ARCHIVE_ROLE"] = "text"
    env["ARCHIVE_HOST_ROOT"] = str(Path(r"C:\Users\fayas"))

    worker_seq = {"n": 0}

    def start_worker():
        worker_seq["n"] += 1
        log_path = out_path.parent / f"d01_worker_{worker_seq['n']}.log"
        f = log_path.open("w", encoding="utf-8")
        p = subprocess.Popen(
            [args.worker_python, "-u", "-m", "scripts.processing.archive_worker"],
            env=env,
            stdout=f,
            stderr=subprocess.STDOUT,
        )
        boot_ms = _wait_worker_polling(p, log_path)
        return p, f, boot_ms

    def stop_worker(proc, logf):
        try:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    capture_output=True,
                    check=False,
                )
            else:
                proc.terminate()
            proc.wait(timeout=15)
        finally:
            logf.close()

    with sync_playwright() as pw:
        for mode in modes:
            if not args.warm_only:
                # 3 genuine cold attempts (fresh worker process + fresh browser context per trial)
                for idx in range(3):
                    proc, logf, boot_ms = start_worker()
                    try:
                        res = _run_one_trial(pw, args.url, args.site, mode, fixtures_dir, boot_ms, is_cold=True)
                        res["trial"] = idx + 1
                        trials.append(res)
                        print(f"[COLD] {mode} #{idx+1} ok={res['ok']} plan={res.get('plan_ms')} detect={res.get('detect_ms')} ret={res.get('retrieval_ms')} total={res.get('total_ms')}", flush=True)
                    finally:
                        stop_worker(proc, logf)

            # 3 warm attempts (single warm worker kept alive across the 3 runs)
            proc, logf, boot_ms = (None, None, None) if args.warm_only else start_worker()
            try:
                # Perform 1 unrecorded warmup so models are resident in memory for all 3 warm attempts.
                warmup = _run_one_trial(pw, args.url, args.site, mode, fixtures_dir, boot_ms, is_cold=False)
                warmup["trial"] = 0
                warmup["warmup"] = True
                for idx in range(3):
                    res = _run_one_trial(pw, args.url, args.site, mode, fixtures_dir, None, is_cold=False)
                    res["trial"] = idx + 1
                    trials.append(res)
                    print(f"[WARM] {mode} #{idx+1} ok={res['ok']} plan={res.get('plan_ms')} detect={res.get('detect_ms')} ret={res.get('retrieval_ms')} total={res.get('total_ms')}", flush=True)
            finally:
                if proc is not None:
                    stop_worker(proc, logf)

    report = {"summary": _summarize(trials), "trials": trials}
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("D-01 COMPLETE:", json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
