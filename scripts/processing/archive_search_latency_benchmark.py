"""Resumable R9h / R10k mandatory 180+ warm + cold performance benchmark.

Runs via real Edge UI + API + worker on an isolated disposable SCOUT stack:
- Config A: map_off (disabled)
- Config B: map_pinned (published revision >= 1 active)
For each map config:
  - >= 1 genuine cold start per mode (text, image, combined) when --manage-worker is set
  - 30 warm text searches (R7e/R8h prompt matrix, 12:55-12:57 IST)
  - 30 warm image-only searches (5 approved SCOUT frames rotated)
  - 30 warm combined searches (5 SCOUT frames x 6 clothing phrases)
Persists every run immediately by unique run_id so interruption resumes cleanly
without duplicate counting, and outputs summary JSON + sanitized CSV.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import statistics
import subprocess
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

try:
    import psutil
except ImportError:
    psutil = None


TEXT_COLORS = ["red", "blue", "black", "white", "green", "yellow"]
TEXT_GARMENTS = ["shirt", "jacket", "hoodie", "sweater", "coat"]
FRAMES = [
    "cam0_124213_100.jpg",
    "obs01_cam0_124204.jpg",
    "obs04_cam2_124204.jpg",
    "obs06_cam2_125004.jpg",
    "obs11_cam7_125504.jpg",
]
COMBINED_TEXTS = [
    "red jacket",
    "blue jeans",
    "white shirt",
    "black hoodie",
    "yellow coat",
    "green sweater",
]


def _percentile(vals: list[float], pct: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, math.ceil(pct / 100.0 * len(s)) - 1))
    return round(s[idx], 1)


def _sys_metrics(worker_pid: int | None) -> dict:
    if psutil is None:
        return {"cpu_pct": None, "ram_free_mb": None, "worker_rss_mb": None}
    vm = psutil.virtual_memory()
    rss = None
    if worker_pid:
        try:
            rss = round(psutil.Process(worker_pid).memory_info().rss / (1024 * 1024), 1)
        except Exception:
            rss = None
    return {
        "cpu_pct": psutil.cpu_percent(interval=None),
        "ram_free_mb": round(vm.available / (1024 * 1024), 1),
        "worker_rss_mb": rss,
    }


def _feature_work_count(req_ctx, api_url: str, site_id: str) -> int:
    ws = req_ctx.get(f"{api_url}/v2/sites/{site_id}/indexing-schedules/workspace").json()
    return sum(
        c["appearance"]["count"] + c["semantic"]["count"] + c["tracking"]["count"]
        for c in ws["progress"]["cameras"].values()
    )


def _ensure_map_config(req_ctx, api_url: str, site_id: str, map_cfg: str) -> int | None:
    cur = req_ctx.get(f"{api_url}/v2/sites/{site_id}/topology/search").json()
    version = cur["version"]
    if map_cfg == "map_off":
        if cur["revision"] is not None:
            resp = req_ctx.put(
                f"{api_url}/v2/sites/{site_id}/topology/search",
                data={"revision": None, "expected_version": version},
            )
            assert resp.ok, resp.text()
        return None
    # map_pinned: ensure at least revision 1 exists and activate latest published revision
    topo = req_ctx.get(f"{api_url}/v2/sites/{site_id}/topology").json()
    rev = topo["revision"]
    if rev < 1:
        cams = req_ctx.get(f"{api_url}/v2/sites/{site_id}/cameras").json()
        cam0 = next(c["id"] for c in cams if c["name"] == "Camera 0")
        cam2 = next(c["id"] for c in cams if c["name"] == "Camera 2")
        pub = req_ctx.post(
            f"{api_url}/v2/sites/{site_id}/topology",
            data={
                "edges": [
                    {
                        "source_camera_id": cam0,
                        "target_camera_id": cam2,
                        "relationship": "transition",
                        "uncertainty": "high",
                        "provenance": "manual",
                    }
                ],
                "layout": {cam0: {"x": 160, "y": 160}, cam2: {"x": 420, "y": 160}},
            },
        )
        assert pub.ok, pub.text()
        rev = pub.json()["revision"]
    if cur["revision"] != rev:
        resp = req_ctx.put(
            f"{api_url}/v2/sites/{site_id}/topology/search",
            data={"revision": rev, "expected_version": version},
        )
        assert resp.ok, resp.text()
    return rev


def _run_trial(
    page,
    url: str,
    api_url: str,
    site_id: str,
    *,
    run_id: str,
    map_cfg: str,
    map_rev: int | None,
    mode: str,
    temp: str,
    prompt_text: str,
    fixture_path: Path | None,
    worker_pid: int | None,
) -> dict:
    t_total_start = time.monotonic()
    page.goto(f"{url}/investigate?site={site_id}", wait_until="domcontentloaded")
    box = page.get_by_role("textbox", name="What are you looking for?")
    box.wait_for(state="visible", timeout=20000)

    detect_ms = None
    select_ms = None
    t_prep0 = time.monotonic()

    if mode in ("image", "combined"):
        assert fixture_path and fixture_path.is_file(), fixture_path
        t_det0 = time.monotonic()
        with page.expect_response(lambda r: "/search-photo/detect" in r.url, timeout=35000) as det_resp:
            page.locator('input[type="file"]').set_input_files(str(fixture_path))
        assert det_resp.value.ok, f"detect failed: {det_resp.value.status}"
        detect_ms = round((time.monotonic() - t_det0) * 1000, 1)

        t_sel0 = time.monotonic()
        numbers = page.locator(".photo-numbers button")
        selected = page.get_by_text("Person selected", exact=True)
        numbers.first.or_(selected).first.wait_for(state="visible", timeout=15000)
        if not selected.is_visible() and numbers.count() > 0:
            use_btn = page.get_by_role("button", name="Use this person", exact=True)
            numbers.first.click()
            if use_btn.is_visible():
                with page.expect_response(
                    lambda r: r.url.endswith("/search-photo") and r.request.method == "PUT",
                    timeout=20000,
                ) as put_resp:
                    use_btn.click()
                assert put_resp.value.ok, put_resp.value.status
        selected.wait_for(state="visible", timeout=15000)
        select_ms = round((time.monotonic() - t_sel0) * 1000, 1)

    if mode in ("text", "combined"):
        box.fill(prompt_text)

    page.get_by_role("button", name="Set date and time", exact=True).click()
    page.get_by_label("Start", exact=True).fill("2026-12-25T12:55:00")
    page.get_by_label("End", exact=True).fill("2026-12-25T12:57:00")
    done_btn = page.get_by_role("button", name="Done", exact=True)
    if done_btn.is_visible():
        done_btn.click()
    input_prep_ms = round((time.monotonic() - t_prep0) * 1000, 1)

    t_plan0 = time.monotonic()
    with page.expect_response(
        lambda r: r.url.endswith("/search-plans") and r.request.method == "POST",
        timeout=65000,
    ) as plan_resp:
        page.get_by_role("button", name="Review search", exact=True).click()
    plan_ms = round((time.monotonic() - t_plan0) * 1000, 1)
    assert plan_resp.value.ok, f"plan failed: {plan_resp.value.status}"
    plan_data = plan_resp.value.json()
    assert plan_data["execution_available"], plan_data
    cam_count = len(plan_data["interpretation"]["camera_scope"]["included_camera_ids"])

    submit_btn = page.get_by_role("button", name="Search indexed footage", exact=True)
    submit_btn.wait_for(state="visible", timeout=15000)
    submit_btn.scroll_into_view_if_needed()

    t_sub0 = time.monotonic()
    req_holder: dict = {}
    ret_holder: dict = {}

    def on_res(resp):
        if "/submit" in resp.url and resp.request.method == "POST":
            req_holder["t"] = time.monotonic()
            req_holder["status"] = resp.status
            try:
                if resp.ok:
                    req_holder["id"] = resp.json().get("id")
            except Exception:
                pass
        elif resp.url.endswith("/results") and resp.request.method == "GET":
            try:
                body = resp.json()
                if body.get("status") != "processing" and body.get("results") is not None:
                    ret_holder["t"] = time.monotonic()
                    ret_holder["status"] = resp.status
                    ret_holder["count"] = len(body.get("results", []))
            except Exception:
                pass

    page.on("response", on_res)
    try:
        submit_btn.click()
        img = page.locator(".live-results img").first
        img.wait_for(state="attached", timeout=90000)
        img.scroll_into_view_if_needed()
        page.wait_for_function(
            """() => {
                const im = document.querySelector('.live-results img');
                return Boolean(im && im.complete && im.naturalWidth > 0);
            }""",
            timeout=25000,
        )
        page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        first_visible_ms = round((time.monotonic() - t_sub0) * 1000, 1)
        page.wait_for_function(
            """() => {
                const imgs = Array.from(document.querySelectorAll('.live-results img'));
                const h = window.innerHeight;
                const vis = imgs.filter(im => { const r = im.getBoundingClientRect(); return r.top < h && r.bottom > 0; });
                return imgs.length > 0 && vis.every(im => im.complete);
            }""",
            timeout=25000,
        )
        page.evaluate("() => new Promise(resolve => requestAnimationFrame(resolve))")
        final_render_ms = round((time.monotonic() - t_sub0) * 1000, 1)
    finally:
        page.remove_listener("response", on_res)

    submit_ms = round((req_holder["t"] - t_sub0) * 1000, 1) if "t" in req_holder else None
    retrieval_ms = (
        round((ret_holder["t"] - req_holder["t"]) * 1000, 1)
        if "t" in ret_holder and "t" in req_holder
        else first_visible_ms
    )
    total_ms = round((time.monotonic() - t_total_start) * 1000, 1)
    sys_m = _sys_metrics(worker_pid)
    return {
        "run_id": run_id,
        "ok": True,
        "map_config": map_cfg,
        "map_revision": map_rev,
        "mode": mode,
        "temp": temp,
        "prompt": prompt_text if mode != "image" else "",
        "fixture": fixture_path.name if fixture_path else None,
        "cameras": cam_count,
        "interval_s": 120,
        "indexed_coverage": "960/960s",
        "request_id": req_holder.get("id"),
        "result_count": ret_holder.get("count", 0),
        "input_prep_ms": input_prep_ms,
        "photo_detect_ms": detect_ms,
        "person_select_ms": select_ms,
        "plan_ms": plan_ms,
        "submit_ms": submit_ms,
        "retrieval_ms": retrieval_ms,
        "first_visible_ms": first_visible_ms,
        "final_render_ms": final_render_ms,
        "total_ms": total_ms,
        **sys_m,
    }


def _wait_worker_polling(proc: subprocess.Popen, log_path: Path, timeout: float = 90.0) -> float:
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        if proc.poll() is not None:
            raise RuntimeError(f"Worker exited prematurely with {proc.returncode}")
        if log_path.exists() and "Polling archive API" in log_path.read_text(encoding="utf-8", errors="ignore"):
            return round((time.monotonic() - t0) * 1000, 1)
        time.sleep(0.25)
    raise TimeoutError("Worker failed to begin polling in time")


def _build_schedule(fixtures_dir: Path, warm_count: int, cold_count: int) -> list[dict]:
    plan: list[dict] = []
    text_prompts = [f"a person wearing a {c} {g}" for c in TEXT_COLORS for g in TEXT_GARMENTS]
    for map_cfg in ("map_off", "map_pinned"):
        for mode in ("text", "image", "combined"):
            for i in range(cold_count):
                prompt_text = text_prompts[i % len(text_prompts)] if mode == "text" else COMBINED_TEXTS[i % len(COMBINED_TEXTS)]
                fixture = None if mode == "text" else (fixtures_dir / FRAMES[i % len(FRAMES)])
                plan.append({
                    "run_id": f"{map_cfg}:{mode}:cold:{i+1:02d}",
                    "map_cfg": map_cfg,
                    "mode": mode,
                    "temp": "cold",
                    "prompt": prompt_text,
                    "fixture": fixture,
                })
            for i in range(warm_count):
                prompt_text = text_prompts[i % len(text_prompts)] if mode == "text" else COMBINED_TEXTS[i % len(COMBINED_TEXTS)]
                fixture = None if mode == "text" else (fixtures_dir / FRAMES[i % len(FRAMES)])
                plan.append({
                    "run_id": f"{map_cfg}:{mode}:warm:{i+1:02d}",
                    "map_cfg": map_cfg,
                    "mode": mode,
                    "temp": "warm",
                    "prompt": prompt_text,
                    "fixture": fixture,
                })
    return plan


def summarize_runs(runs: list[dict]) -> dict:
    summary = {}
    metrics = (
        "input_prep_ms",
        "photo_detect_ms",
        "person_select_ms",
        "plan_ms",
        "submit_ms",
        "retrieval_ms",
        "first_visible_ms",
        "final_render_ms",
        "total_ms",
    )
    for map_cfg in ("map_off", "map_pinned"):
        for mode in ("text", "image", "combined"):
            for temp in ("cold", "warm"):
                sub = [r for r in runs if r["map_config"] == map_cfg and r["mode"] == mode and r["temp"] == temp]
                if not sub:
                    continue
                ok_rows = [r for r in sub if r.get("ok")]
                key = f"{map_cfg}.{mode}.{temp}"
                entry = {"n": len(sub), "ok": len(ok_rows), "failures": len(sub) - len(ok_rows)}
                for m in metrics:
                    vals = [r[m] for r in ok_rows if r.get(m) is not None]
                    if vals:
                        entry[m] = {
                            "min": round(min(vals), 1),
                            "median": round(statistics.median(vals), 1),
                            "p95": _percentile(vals, 95),
                            "max": round(max(vals), 1),
                        }
                summary[key] = entry
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:5180")
    parser.add_argument("--api", default="http://127.0.0.1:8079")
    parser.add_argument("--site", default="1c239d67-8175-4d63-a8c0-9b4db5de2f4a")
    parser.add_argument("--fixtures", default="artifacts/qa/r11h/fixtures")
    parser.add_argument("--warm-count", type=int, default=30)
    parser.add_argument("--cold-count", type=int, default=1)
    parser.add_argument("--manage-worker", action="store_true")
    parser.add_argument("--worker-python", default=r".venv-worker\Scripts\python.exe")
    parser.add_argument("--out", default="artifacts/qa/h4h5/perf_180_runs.json")
    args = parser.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path = out_path.with_name(out_path.stem.replace("_runs", "_summary") + ".json")
    csv_path = out_path.with_suffix(".csv")

    existing: list[dict] = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else []
    done_ids = {r["run_id"] for r in existing if r.get("ok")}
    schedule = _build_schedule(Path(args.fixtures), args.warm_count, args.cold_count)
    pending = [item for item in schedule if item["run_id"] not in done_ids]

    worker_proc = None
    worker_logf = None
    worker_seq = 0
    env = os.environ.copy()
    env["API_BASE_URL"] = args.api
    env["ARCHIVE_ROLE"] = "text"
    env["ARCHIVE_HOST_ROOT"] = r"C:\Users\fayas"

    def stop_worker():
        nonlocal worker_proc, worker_logf
        if worker_proc is not None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(worker_proc.pid)], capture_output=True, check=False)
            else:
                worker_proc.terminate()
            worker_proc.wait(timeout=15)
            worker_proc = None
        if worker_logf is not None:
            worker_logf.close()
            worker_logf = None

    def start_worker() -> float:
        nonlocal worker_proc, worker_logf, worker_seq
        stop_worker()
        worker_seq += 1
        lp = out_path.parent / f"perf_worker_{worker_seq}.log"
        worker_logf = lp.open("w", encoding="utf-8")
        worker_proc = subprocess.Popen(
            [args.worker_python, "-u", "-m", "scripts.processing.archive_worker"],
            env=env,
            stdout=worker_logf,
            stderr=subprocess.STDOUT,
        )
        return _wait_worker_polling(worker_proc, lp)

    try:
        with sync_playwright() as pw:
            req_ctx = pw.request.new_context(base_url=args.api)
            jobs_before = _feature_work_count(req_ctx, args.api, args.site)
            browser = pw.chromium.launch(channel="msedge")
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            page = ctx.new_page()
            active_cfg = None
            active_rev = None
            warmed_key = None
            runs_in_ctx = 0

            if not args.manage_worker:
                # Find any running worker PID heuristically only for telemetry if psutil exists
                pass

            for idx, item in enumerate(pending):
                print(f"[START {idx+1}/{len(pending)}] {item['run_id']}", flush=True)
                if item["map_cfg"] != active_cfg:
                    print(f"  configuring map={item['map_cfg']}", flush=True)
                    active_cfg = item["map_cfg"]
                    active_rev = _ensure_map_config(req_ctx, args.api, args.site, active_cfg)

                # Rotate browser context every 15 runs to prevent Edge memory bloat on 16GB host
                if runs_in_ctx >= 15 or item["temp"] == "cold":
                    ctx.close()
                    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
                    page = ctx.new_page()
                    runs_in_ctx = 0

                if args.manage_worker and item["temp"] == "cold":
                    print("  restarting cold worker...", flush=True)
                    boot_ms = start_worker()
                    print(f"  worker ready boot_ms={boot_ms}", flush=True)
                    warmed_key = (item["map_cfg"], item["mode"])
                elif args.manage_worker and worker_proc is None:
                    start_worker()

                # Perform 1 unrecorded warmup after cold transition before warm sequence if needed
                wk = (item["map_cfg"], item["mode"])
                if item["temp"] == "warm" and warmed_key != wk:
                    try:
                        _run_trial(
                            page, args.url, args.api, args.site,
                            run_id=f"warmup:{item['map_cfg']}:{item['mode']}",
                            map_cfg=item["map_cfg"], map_rev=active_rev,
                            mode=item["mode"], temp="warmup",
                            prompt_text=item["prompt"], fixture_path=item["fixture"],
                            worker_pid=worker_proc.pid if worker_proc else None,
                        )
                    except Exception:
                        pass
                    warmed_key = wk

                try:
                    row = _run_trial(
                        page, args.url, args.api, args.site,
                        run_id=item["run_id"], map_cfg=item["map_cfg"], map_rev=active_rev,
                        mode=item["mode"], temp=item["temp"],
                        prompt_text=item["prompt"], fixture_path=item["fixture"],
                        worker_pid=worker_proc.pid if worker_proc else None,
                    )
                    if item["temp"] == "cold" and args.manage_worker:
                        row["worker_boot_ms"] = boot_ms
                except Exception as exc:
                    row = {
                        "run_id": item["run_id"],
                        "ok": False,
                        "map_config": item["map_cfg"],
                        "map_revision": active_rev,
                        "mode": item["mode"],
                        "temp": item["temp"],
                        "error": str(exc)[:300],
                    }

                existing = [r for r in existing if r["run_id"] != row["run_id"]]
                existing.append(row)
                out_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")
                runs_in_ctx += 1
                print(
                    f"[{len(existing)}/{len(schedule)}] {row['run_id']} ok={row['ok']} "
                    f"first={row.get('first_visible_ms')} ret={row.get('retrieval_ms')} total={row.get('total_ms')}",
                    flush=True,
                )

            jobs_after = _feature_work_count(req_ctx, args.api, args.site)
            ctx.close()
            browser.close()
            req_ctx.dispose()
    finally:
        if args.manage_worker:
            stop_worker()

    summary = {
        "total_runs": len(existing),
        "ok_runs": sum(1 for r in existing if r.get("ok")),
        "failed_runs": sum(1 for r in existing if not r.get("ok")),
        "feature_work_before": jobs_before if pending else None,
        "feature_work_after": jobs_after if pending else None,
        "groups": summarize_runs(existing),
    }
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    cols = [
        "run_id", "ok", "map_config", "map_revision", "mode", "temp", "cameras",
        "interval_s", "indexed_coverage", "result_count", "input_prep_ms",
        "photo_detect_ms", "person_select_ms", "plan_ms", "submit_ms",
        "retrieval_ms", "first_visible_ms", "final_render_ms", "total_ms",
        "cpu_pct", "ram_free_mb", "worker_rss_mb",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in existing:
            w.writerow(r)

    print(json.dumps(summary, indent=2))
    assert summary["failed_runs"] == 0, f"Failed runs: {summary['failed_runs']}"


if __name__ == "__main__":
    main()
