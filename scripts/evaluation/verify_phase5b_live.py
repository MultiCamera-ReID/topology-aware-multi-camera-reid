"""Live Phase 5B end-to-end verification against isolated PostgreSQL + pgvector.

Runs real uvicorn FastAPI servers, real native .venv-worker archive_worker
subprocesses, and real registered ViT-B/16 (frozen + epoch 5) inference
sequentially against the isolated database scout_epoch5_phase4_db on
127.0.0.1:15432. Never modifies existing dev databases or Docker volumes.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import httpx
import numpy as np
from PIL import Image
from sqlalchemy import create_engine, text


def rss_mib(pid: int) -> float | None:
    try:
        out = subprocess.check_output(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                f"(Get-Process -Id {pid} -ErrorAction SilentlyContinue).WorkingSet64",
            ],
            text=True,
        ).strip()
        return round(int(out) / (1024 * 1024), 1) if out else None
    except Exception:
        return None


DB_HOST = "127.0.0.1"
DB_PORT = 15432
DB_NAME = "scout_epoch5_phase4_db"
DB_USER = "scout_phase4_user"
DB_PASS = "phase4_disposable_local_only"
DB_URL = f"postgresql+psycopg://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

EPOCH5_ID = "0e3ab08e2f66254b2c3c2b3831b696200b4097aab44135e9f8dbee2d78b5ee4e"
POLICY_YAML = str(Path("configs/experiments/clipreid_epoch5_thresholds.yaml").resolve())
API_PY = sys.executable
WORKER_PY = str(Path(".venv-worker/Scripts/python.exe").resolve())
ARCHIVE_ROOT = Path("artifacts/epoch5_phase5b/live_archive").resolve()
MEDIA_ROOT = Path("artifacts/epoch5_phase5b/live_media").resolve()
OUT_JSON = Path("artifacts/epoch5_phase5b/live_pg_verification.json")


def ensure_junction(link: Path, target: Path) -> bool:
    """Create a temporary directory junction if link does not already exist."""
    if link.exists() or os.path.lexists(link):
        cur = os.path.normcase(os.readlink(link)).removeprefix("\\\\?\\")
        want = os.path.normcase(os.path.abspath(target))
        if cur != want:
            raise RuntimeError(f"Unexpected existing {link} target: {cur}")
        return True
    subprocess.run(
        ["cmd", "/c", "mklink", "/J", os.path.abspath(link), os.path.abspath(target)],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    return True


def remove_junction(link: Path) -> None:
    if os.path.lexists(link):
        subprocess.run(["cmd", "/c", "rmdir", os.path.abspath(link)], check=True)


def wait_http(url: str, timeout_s: float = 45.0) -> float:
    t0 = time.perf_counter()
    deadline = t0 + timeout_s
    while time.perf_counter() < deadline:
        try:
            r = httpx.get(url, timeout=2.0)
            if r.status_code == 200:
                return time.perf_counter() - t0
        except Exception:
            pass
        time.sleep(0.3)
    raise TimeoutError(f"Service did not become ready: {url}")


def start_api(port: int, model_env: str, policy_path: str, log_path: Path):
    env = os.environ.copy()
    env.update(
        POSTGRES_HOST=DB_HOST,
        POSTGRES_PORT=str(DB_PORT),
        POSTGRES_DB=DB_NAME,
        POSTGRES_USER=DB_USER,
        POSTGRES_PASSWORD=DB_PASS,
        ARCHIVE_REID_MODEL=model_env,
        ARCHIVE_REID_POLICY_PATH=policy_path,
        ARCHIVE_ROOT=str(ARCHIVE_ROOT),
        ARCHIVE_MEDIA_ROOT=str(MEDIA_ROOT),
        ARCHIVE_ALLOW_TEST_SITES="1",
        PERSONREID_ACCESS="development",
    )
    log = log_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [
            API_PY,
            "-m",
            "uvicorn",
            "app.api.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    startup_s = wait_http(f"http://127.0.0.1:{port}/health")
    return proc, log, startup_s


def start_worker(port: int, log_path: Path):
    env = os.environ.copy()
    env.update(
        API_BASE_URL=f"http://127.0.0.1:{port}",
        ARCHIVE_ROLE="all",
        ARCHIVE_DEVICE="cpu",
        ARCHIVE_MEDIA_ROOT=str(MEDIA_ROOT),
        ARCHIVE_APPEARANCE_BATCH="0",
        PYTHONPATH=str(Path.cwd()),
    )
    log = log_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [WORKER_PY, "-m", "scripts.processing.archive_worker"],
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    return proc, log


def stop_proc(proc: subprocess.Popen | None, log) -> None:
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    if log is not None:
        log.close()


def wait_work_complete(
    client: httpx.Client, site: str, work_req_id: str, timeout_s=180
):
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        r = client.get(f"/v2/sites/{site}/work-requests/{work_req_id}")
        r.raise_for_status()
        body = r.json()
        counts = body.get("work", {})
        if counts.get("failed", 0) > 0:
            raise RuntimeError(f"Worker failed job: {body}")
        total = sum(
            counts.get(k, 0)
            for k in ("pending", "queued", "leased", "complete", "failed", "blocked")
        )
        if total == 0:
            raise RuntimeError(f"Zero work rows attached: {body}")
        if total > 0 and counts.get("complete", 0) == total:
            return body
        time.sleep(0.5)
    raise TimeoutError(f"Work request did not complete in {timeout_s}s")


def seed_isolated_site(engine) -> dict:
    """Seed one disposable 2-cam site with 8 real SCOUT tracks + real JPEG crops."""
    if MEDIA_ROOT.exists():
        shutil.rmtree(MEDIA_ROOT)
    MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
    if ARCHIVE_ROOT.exists():
        shutil.rmtree(ARCHIVE_ROOT)
    ARCHIVE_ROOT.mkdir(parents=True, exist_ok=True)

    # Create tiny local-folder recording placeholders for inspect_scope checks.
    # Tracking work is already marked complete, so workers never decode them.
    rec_files: dict[int, tuple[str, int, int, str]] = {}
    import hashlib

    for cam in (1, 2):
        folder = ARCHIVE_ROOT / f"cam{cam}"
        folder.mkdir(parents=True, exist_ok=True)
        rel_key = f"cam{cam}/phase5b_cam_{cam}.mp4"
        fp_path = ARCHIVE_ROOT / rel_key
        payload = f"phase5b-placeholder-cam-{cam}\n".encode()
        fp_path.write_bytes(payload)
        st = fp_path.stat()
        rec_files[cam] = (
            rel_key,
            st.st_size,
            st.st_mtime_ns,
            hashlib.sha256(payload).hexdigest(),
        )

    fix = json.loads(
        Path("artifacts/epoch5_phase4/fixtures/pilot_2cam.json").read_text(
            encoding="utf-8"
        )
    )
    crop_lookup = {c["rel_path"]: Path(c["abs_path"]) for c in fix["crops"]}
    by_pid_cam: dict[int, dict[int, list[dict]]] = {}
    for t in fix["tracks"]:
        if t["gt_pid"] is not None:
            by_pid_cam.setdefault(t["gt_pid"], {}).setdefault(t["camera"], []).append(t)

    selected = []
    seen = set()
    for pid in sorted(p for p, cm in by_pid_cam.items() if len(cm) >= 2)[:3]:
        for cam in (1, 2):
            tr = by_pid_cam[pid][cam][0]
            if tr["key"] not in seen:
                selected.append(tr)
                seen.add(tr["key"])
    for tag in ("absent_from_other_cameras", "low_confidence"):
        for t in fix["tracks"]:
            if (
                t["gt_pid"] is not None
                and tag in t["difficulty_tags"]
                and t["key"] not in seen
            ):
                selected.append(t)
                seen.add(t["key"])
                break

    # Resolve tracking fingerprint via actual app helper.
    sys.path.insert(0, str(Path.cwd()))
    from app.api.search_plans import _features

    os.environ["ARCHIVE_REID_MODEL"] = "base"
    tracking_fp = _features()["tracking"]

    t0 = datetime(2026, 1, 2, 10, 0, tzinfo=UTC)
    t1 = t0 + timedelta(minutes=5)
    site_name = f"phase5b-live-{secrets.token_hex(4)}"

    with engine.begin() as conn:
        assert conn.scalar(text("SELECT current_database()")) == DB_NAME
        site_id = conn.scalar(
            text(
                "INSERT INTO archive_sites(name, timezone, site_kind) "
                "VALUES (:n, 'UTC', 'qa') RETURNING id"
            ),
            {"n": site_name},
        )
        src_id = conn.scalar(
            text(
                "INSERT INTO archive_sources(site_id, adapter, settings) "
                "VALUES (:s, 'local-folder', CAST(:cfg AS jsonb)) RETURNING id"
            ),
            {
                "s": site_id,
                "cfg": json.dumps(
                    {
                        "root": str(ARCHIVE_ROOT),
                        "channel_paths": {"1": "cam1", "2": "cam2"},
                    }
                ),
            },
        )
        cams = {}
        segs = {}
        tracking_works = {}
        for cam in (1, 2):
            rel_key, file_bytes, modified_ns, file_fp = rec_files[cam]
            cid = conn.scalar(
                text(
                    "INSERT INTO archive_cameras(site_id, name) "
                    "VALUES (:s, :n) RETURNING id"
                ),
                {"s": site_id, "n": f"cam {cam}"},
            )
            bid = conn.scalar(
                text(
                    "INSERT INTO archive_channel_bindings("
                    "site_id, source_id, channel, camera_id, active) "
                    "VALUES (:s, :src, :ch, :c, tstzrange(:t0, :t1, '[)')) RETURNING id"
                ),
                {
                    "s": site_id,
                    "src": src_id,
                    "ch": str(cam),
                    "c": cid,
                    "t0": t0,
                    "t1": t1,
                },
            )
            rid = conn.scalar(
                text(
                    "INSERT INTO archive_recordings(site_id, source_id, external_key) "
                    "VALUES (:s, :src, :k) RETURNING id"
                ),
                {"s": site_id, "src": src_id, "k": rel_key},
            )
            rev_id = conn.scalar(
                text(
                    "INSERT INTO archive_recording_revisions("
                    "site_id, source_id, recording_id, binding_id, fingerprint, "
                    "time_base_num, time_base_den, clock_revision, starts_at, ends_at) "
                    "VALUES (:s, :src, :r, :b, :fp, 1, 1000000, 'phase5b-v1', :t0, :t1) "
                    "RETURNING id"
                ),
                {
                    "s": site_id,
                    "src": src_id,
                    "r": rid,
                    "b": bid,
                    "fp": file_fp,
                    "t0": t0,
                    "t1": t1,
                },
            )
            conn.execute(
                text(
                    "INSERT INTO archive_source_files("
                    "site_id, source_id, recording_id, external_key, "
                    "file_bytes, modified_ns, fingerprint, revision_id) "
                    "VALUES (:s, :src, :r, :k, :sz, :mt, :fp, :rev)"
                ),
                {
                    "s": site_id,
                    "src": src_id,
                    "r": rid,
                    "k": rel_key,
                    "sz": file_bytes,
                    "mt": modified_ns,
                    "fp": file_fp,
                    "rev": rev_id,
                },
            )
            conn.execute(
                text(
                    "INSERT INTO archive_revision_status("
                    "site_id, revision_id, current_revision, available) "
                    "VALUES (:s, :rev, true, true)"
                ),
                {"s": site_id, "rev": rev_id},
            )
            from app.storage.archive import register_segments

            register_segments(conn, site_id, rev_id)
            seg_id = conn.scalar(
                text(
                    "SELECT id FROM archive_segments "
                    "WHERE site_id=:s AND revision_id=:rev ORDER BY starts_at LIMIT 1"
                ),
                {"s": site_id, "rev": rev_id},
            )
            work_id = conn.scalar(
                text(
                    "INSERT INTO archive_feature_work("
                    "site_id, segment_id, stage, fingerprint, state, attempt, "
                    "queue_class, output_count) "
                    "VALUES (:s, :seg, 'tracking', :fp, 'complete', 1, 0, 4) "
                    "RETURNING id"
                ),
                {"s": site_id, "seg": seg_id, "fp": tracking_fp},
            )
            cams[cam] = str(cid)
            segs[cam] = str(seg_id)
            tracking_works[cam] = str(work_id)

        # Save topology revision 1 with transition cam 1 -> cam 2 [15, 25, 40]s.
        topo_edges = [
            {
                "source_camera_id": cams[1],
                "target_camera_id": cams[2],
                "relationship": "transition",
                "travel_seconds": [15, 25, 40],
                "uncertainty": "low",
            }
        ]
        conn.execute(
            text(
                "INSERT INTO archive_topology_revisions(site_id, revision, edges, layout) "
                "VALUES (:s, 1, CAST(:e AS jsonb), '{}'::jsonb)"
            ),
            {"s": site_id, "e": json.dumps(topo_edges)},
        )
        conn.execute(
            text(
                "INSERT INTO archive_map_search(site_id, revision, version) "
                "VALUES (:s, 1, 1)"
            ),
            {"s": site_id},
        )

        # Seed tracks, observations, and real JPEG crops.
        query_jpeg_path = None
        seeded_tracks = []
        for idx, tr in enumerate(selected):
            cam = int(tr["camera"])
            # Make first cam1->cam2 pair deliberately 0.1s apart (too_fast conflict).
            start_us = (idx * 100_000) if idx < 2 else (idx * 30_000_000)
            end_us = start_us + 2_000_000
            tid = conn.scalar(
                text(
                    "INSERT INTO archive_tracks(site_id, work_id, local_key, start_us, end_us) "
                    "VALUES (:s, :w, :k, :st, :en) RETURNING id"
                ),
                {
                    "s": site_id,
                    "w": UUID(tracking_works[cam]),
                    "k": tr["key"],
                    "st": start_us,
                    "en": end_us,
                },
            )
            for c_i, rel in enumerate(tr["crop_paths"]):
                src_png = crop_lookup[rel]
                locator = f"v2_media/{site_id}/phase5b/{tr['key']}-{c_i}.jpg"
                dest = MEDIA_ROOT / str(site_id) / "phase5b" / f"{tr['key']}-{c_i}.jpg"
                dest.parent.mkdir(parents=True, exist_ok=True)
                with Image.open(src_png) as img:
                    img.convert("RGB").save(dest, format="JPEG", quality=92)
                if query_jpeg_path is None:
                    query_jpeg_path = dest
                obs_id = conn.scalar(
                    text(
                        "INSERT INTO archive_observations(site_id, track_id, frame, offset_us, evidence) "
                        "VALUES (:s, :t, :f, :o, CAST(:e AS jsonb)) RETURNING id"
                    ),
                    {
                        "s": site_id,
                        "t": tid,
                        "f": tr["start_frame"] + c_i,
                        "o": start_us + c_i * 500_000,
                        "e": json.dumps({"quality": 0.8, "box": [0, 0, 64, 128]}),
                    },
                )
                conn.execute(
                    text(
                        "INSERT INTO archive_media(site_id, observation_id, locator, file_bytes) "
                        "VALUES (:s, :o, :l, :b)"
                    ),
                    {"s": site_id, "o": obs_id, "l": locator, "b": dest.stat().st_size},
                )
            seeded_tracks.append(
                {
                    "track_id": str(tid),
                    "key": tr["key"],
                    "camera": cam,
                    "pid": tr["gt_pid"],
                }
            )

    return {
        "site_id": str(site_id),
        "site_name": site_name,
        "cameras": cams,
        "tracking_fp": tracking_fp,
        "starts_at": t0.isoformat().replace("+00:00", "Z"),
        "ends_at": t1.isoformat().replace("+00:00", "Z"),
        "tracks": seeded_tracks,
        "query_jpeg": str(query_jpeg_path),
    }


def db_vector_summary(engine, site_id: str) -> dict:
    with engine.connect() as conn:
        models = (
            conn.execute(
                text(
                    "SELECT id::text, fingerprint, dimensions, preprocessing, metric "
                    "FROM archive_model_versions WHERE site_id=:s ORDER BY fingerprint"
                ),
                {"s": UUID(site_id)},
            )
            .mappings()
            .all()
        )
        per_model = []
        for m in models:
            vecs = conn.execute(
                text(
                    "SELECT owner_id::text, embedding::text FROM archive_appearance_vectors "
                    "WHERE site_id=:s AND model_id=:m ORDER BY owner_id"
                ),
                {"s": UUID(site_id), "m": UUID(m["id"])},
            ).all()
            norms = []
            for _, raw in vecs:
                arr = np.fromstring(raw.strip("[]"), sep=",", dtype=np.float32)
                assert arr.shape == (1280,) and np.isfinite(arr).all()
                norms.append(float(np.linalg.norm(arr)))
            per_model.append(
                {
                    "fingerprint": m["fingerprint"],
                    "dimensions": m["dimensions"],
                    "preprocessing": m["preprocessing"],
                    "metric": m["metric"],
                    "vector_count": len(vecs),
                    "min_norm": round(min(norms), 6) if norms else None,
                    "max_norm": round(max(norms), 6) if norms else None,
                }
            )
        db_bytes = conn.scalar(text("SELECT pg_database_size(current_database())"))
    return {"models": per_model, "database_bytes": int(db_bytes)}


def run_image_search(
    client: httpx.Client,
    site: str,
    query_jpeg: Path,
    cameras: list[str],
    start: str,
    end: str,
):
    session_key = secrets.token_urlsafe(32)
    data = query_jpeg.read_bytes()
    r = client.put(
        f"/v2/sites/{site}/search-photo",
        content=data,
        headers={
            "Content-Type": "image/jpeg",
            "x-photo-session": session_key,
            "x-photo-crop": "full",
            "x-photo-filename": "query.jpg",
        },
    )
    r.raise_for_status()
    ref = r.json()["reference"]
    headers = {"x-photo-session": session_key, "x-photo-reference": ref}

    plan_resp = client.post(
        f"/v2/sites/{site}/search-plans",
        json={
            "prompt": "",
            "camera_ids": cameras,
            "coverage_window": {"start": start, "end": end},
        },
        headers=headers,
    )
    plan_resp.raise_for_status()
    plan_body = plan_resp.json()
    plan_id = plan_body["processing"]["id"]

    sub_resp = client.post(
        f"/v2/sites/{site}/search-plans/{plan_id}/submit",
        headers={**headers, "Idempotency-Key": f"p5b-{secrets.token_hex(6)}"},
    )
    sub_resp.raise_for_status()
    req_id = sub_resp.json()["id"]

    t0 = time.perf_counter()
    res = client.get(
        f"/v2/sites/{site}/search-requests/{req_id}/results", headers=headers
    )
    cold_ms = (time.perf_counter() - t0) * 1000.0
    res.raise_for_status()
    body = res.json()

    t1 = time.perf_counter()
    res2 = client.get(
        f"/v2/sites/{site}/search-requests/{req_id}/results", headers=headers
    )
    warm_ms = (time.perf_counter() - t1) * 1000.0
    res2.raise_for_status()
    return req_id, body, res2.json(), round(cold_ms, 2), round(warm_ms, 2), headers


def main() -> None:
    log_dir = Path("artifacts/epoch5_phase5b/logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    engine = create_engine(DB_URL, pool_pre_ping=True)
    reg_link = Path("artifacts/encoders")
    created_junction = ensure_junction(reg_link, Path("artifacts/replay05/registry"))

    api_proc = api_log = wk_proc = wk_log = None
    report: dict = {
        "schema": "epoch5-phase5b-live-pg-v1",
        "database": DB_NAME,
        "port": DB_PORT,
    }
    try:
        seed = seed_isolated_site(engine)
        site = seed["site_id"]
        cam_list = list(seed["cameras"].values())
        report["site"] = {"name": seed["site_name"], "tracks": len(seed["tracks"])}

        # ------------------------------------------------------------------
        # 1. EPOCH 5: live API + real worker + real inference + PG persistence
        # ------------------------------------------------------------------
        api_proc, api_log, e5_startup = start_api(
            18001, EPOCH5_ID, POLICY_YAML, log_dir / "api_epoch5.log"
        )
        wk_proc, wk_log = start_worker(18001, log_dir / "worker_epoch5.log")
        client = httpx.Client(base_url="http://127.0.0.1:18001", timeout=120.0)

        from app.api.search_plans import _features

        os.environ["ARCHIVE_REID_MODEL"] = EPOCH5_ID
        e5_features = _features()
        wp = client.post(
            f"/v2/sites/{site}/work-plans",
            json={
                "camera_ids": cam_list,
                "starts_at": seed["starts_at"],
                "ends_at": seed["ends_at"],
                "features": {
                    "tracking": e5_features["tracking"],
                    "appearance": e5_features["appearance"],
                },
            },
        )
        wp.raise_for_status()
        ws = client.post(
            f"/v2/sites/{site}/work-plans/{wp.json()['id']}/submit",
            headers={"Idempotency-Key": f"idx-e5-{secrets.token_hex(4)}"},
        )
        ws.raise_for_status()
        t_idx = time.perf_counter()
        wait_work_complete(client, site, ws.json()["id"])
        e5_index_s = round(time.perf_counter() - t_idx, 2)

        req_id, sr, sr_warm, cold_ms, warm_ms, photo_hdrs = run_image_search(
            client,
            site,
            Path(seed["query_jpeg"]),
            cam_list,
            seed["starts_at"],
            seed["ends_at"],
        )
        assert sr["appearance_policy"].startswith("epoch5-conservative-v1:")
        assert sr["auto_link_enabled"] is False
        assert sr["review_only"] is True
        assert sr["association"]["appearance_links"] == 0
        assert sr["association"]["topology_links"] == 0
        assert len({r["appearance_group"] for r in sr["results"]}) == len(sr["results"])
        assert sr_warm["saved_review"] is True

        # Journey evaluation + operator review (accept, reject) + undo!
        top_media = sr["results"][0]["media_id"]
        jp = client.post(
            f"/v2/sites/{site}/search-requests/{req_id}/journey-plans",
            json={
                "media_id": top_media,
                "camera_ids": cam_list,
                "window": {
                    "start": seed["starts_at"].replace("Z", ""),
                    "end": seed["ends_at"].replace("Z", ""),
                    "timezone": "UTC",
                },
            },
        )
        jp.raise_for_status()
        jid = jp.json()["id"]
        je = client.post(
            f"/v2/sites/{site}/search-requests/{req_id}/journeys/{jid}/evaluate"
        )
        je.raise_for_status()
        jbody = je.json()
        assert jbody["result"]["review_only"] is True
        assert jbody["result"]["auto_link_enabled"] is False
        assert jbody["result"]["policy_identity"].startswith("epoch5-conservative-v1:")
        cands = jbody["result"]["candidates"]
        c0, c1 = cands[0]["track_id"], cands[1]["track_id"]

        rv1 = client.put(
            f"/v2/sites/{site}/search-requests/{req_id}/journeys/{jid}/review",
            json={
                "version": jbody["version"],
                "decisions": {c0: "accepted", c1: "rejected"},
            },
        )
        rv1.raise_for_status()
        assert rv1.json()["version"] == 1
        assert rv1.json()["decisions"] == {c0: "accepted", c1: "rejected"}

        # Undo c0, keep c1 rejected.
        rv2 = client.put(
            f"/v2/sites/{site}/search-requests/{req_id}/journeys/{jid}/review",
            json={"version": 1, "decisions": {c1: "rejected"}},
        )
        rv2.raise_for_status()
        assert rv2.json()["version"] == 2
        assert rv2.json()["decisions"] == {c1: "rejected"}

        client.close()
        e5_rss_api = rss_mib(api_proc.pid)
        e5_rss_wk = rss_mib(wk_proc.pid)
        stop_proc(wk_proc, wk_log)
        wk_proc = wk_log = None
        stop_proc(api_proc, api_log)
        api_proc = api_log = None

        vecs_before_restart = db_vector_summary(engine, site)

        # ------------------------------------------------------------------
        # 2. RESTART PERSISTENCE: fresh API + fresh worker on SAME DB
        # ------------------------------------------------------------------
        api_proc, api_log, _ = start_api(
            18001, EPOCH5_ID, POLICY_YAML, log_dir / "api_epoch5_restart.log"
        )
        wk_proc, wk_log = start_worker(18001, log_dir / "worker_epoch5_restart.log")
        client = httpx.Client(base_url="http://127.0.0.1:18001", timeout=60.0)
        reopen_sr = client.get(f"/v2/sites/{site}/search-requests/{req_id}/results")
        reopen_sr.raise_for_status()
        assert reopen_sr.json()["saved_review"] is True
        assert reopen_sr.json()["appearance_policy"] == sr["appearance_policy"]
        assert reopen_sr.json()["review_only"] is True
        reopen_j = client.get(
            f"/v2/sites/{site}/search-requests/{req_id}/journeys/{jid}"
        )
        reopen_j.raise_for_status()
        assert reopen_j.json()["version"] == 2
        assert reopen_j.json()["decisions"] == {c1: "rejected"}
        client.close()
        stop_proc(wk_proc, wk_log)
        wk_proc = wk_log = None
        stop_proc(api_proc, api_log)
        api_proc = api_log = None
        vecs_after_restart = db_vector_summary(engine, site)
        assert vecs_before_restart["models"] == vecs_after_restart["models"]

        report["epoch5"] = {
            "api_startup_s": round(e5_startup, 2),
            "indexing_elapsed_s": e5_index_s,
            "image_search_cold_ms": cold_ms,
            "image_search_warm_replay_ms": warm_ms,
            "api_rss_mib": e5_rss_api,
            "worker_rss_mib": e5_rss_wk,
            "policy_identity": sr["appearance_policy"],
            "auto_link_enabled": sr["auto_link_enabled"],
            "review_only": sr["review_only"],
            "topology_revision": sr["association"]["topology_revision"],
            "topology_configured": sr["association"]["topology_configured"],
            "appearance_links": sr["association"]["appearance_links"],
            "topology_links": sr["association"]["topology_links"],
            "suggested_links": sr["association"]["suggested_links"],
            "confidence_tiers": {
                tier: sum(
                    1
                    for p in sr["association"]["candidate_pairs"]
                    if (p.get("confidence") or {}).get("tier") == tier
                )
                for tier in ("high", "medium", "low")
            },
            "topology_conflicts": sum(
                1
                for p in sr["association"]["candidate_pairs"]
                if p.get("topology_reason")
                in {
                    "too_fast",
                    "blocked_path",
                    "non_overlapping",
                    "travel_bounds",
                    "overlap_conflict",
                }
            ),
            "unique_groups": len({r["appearance_group"] for r in sr["results"]}),
            "results_count": len(sr["results"]),
            "journey_candidates": len(cands),
            "journey_topology_reasons": sorted(
                {str(c.get("topology_reason")) for c in cands}
            ),
            "review_undo_persisted": True,
            "restart_persistence_ok": True,
        }

        # ------------------------------------------------------------------
        # 3. FAIL-CLOSED CHECK: Epoch 5 API with missing policy path -> 503
        # ------------------------------------------------------------------
        api_proc, api_log, _ = start_api(
            18001, EPOCH5_ID, "", log_dir / "api_epoch5_nopolicy.log"
        )
        r503 = httpx.get(
            f"http://127.0.0.1:18001/v2/sites/{site}/search-requests/{req_id}/results",
            timeout=30.0,
        )
        assert r503.status_code == 503, (
            f"Expected 503, got {r503.status_code}: {r503.text}"
        )
        report["fail_closed_missing_policy_status"] = r503.status_code
        stop_proc(api_proc, api_log)
        api_proc = api_log = None

        # ------------------------------------------------------------------
        # 4. FROZEN: live API + real worker + cross-model DB isolation
        # ------------------------------------------------------------------
        api_proc, api_log, fr_startup = start_api(
            18000, "base", "", log_dir / "api_frozen.log"
        )
        wk_proc, wk_log = start_worker(18000, log_dir / "worker_frozen.log")
        client = httpx.Client(base_url="http://127.0.0.1:18000", timeout=120.0)

        from app.api.search_plans import _features

        os.environ["ARCHIVE_REID_MODEL"] = "base"
        fr_features = _features()
        wpf = client.post(
            f"/v2/sites/{site}/work-plans",
            json={
                "camera_ids": cam_list,
                "starts_at": seed["starts_at"],
                "ends_at": seed["ends_at"],
                "features": {
                    "tracking": fr_features["tracking"],
                    "appearance": fr_features["appearance"],
                },
            },
        )
        wpf.raise_for_status()
        wsf = client.post(
            f"/v2/sites/{site}/work-plans/{wpf.json()['id']}/submit",
            headers={"Idempotency-Key": f"idx-fr-{secrets.token_hex(4)}"},
        )
        wsf.raise_for_status()
        t_idx = time.perf_counter()
        wait_work_complete(client, site, wsf.json()["id"])
        fr_index_s = round(time.perf_counter() - t_idx, 2)

        _, fsr, _, f_cold_ms, f_warm_ms, _ = run_image_search(
            client,
            site,
            Path(seed["query_jpeg"]),
            cam_list,
            seed["starts_at"],
            seed["ends_at"],
        )
        assert fsr["appearance_policy"].startswith("frozen-default-v1:")
        assert fsr["auto_link_enabled"] is True
        assert fsr["review_only"] is False
        client.close()
        stop_proc(wk_proc, wk_log)
        wk_proc = wk_log = None
        stop_proc(api_proc, api_log)
        api_proc = api_log = None

        report["frozen"] = {
            "api_startup_s": round(fr_startup, 2),
            "indexing_elapsed_s": fr_index_s,
            "image_search_cold_ms": f_cold_ms,
            "image_search_warm_replay_ms": f_warm_ms,
            "policy_identity": fsr["appearance_policy"],
            "auto_link_enabled": fsr["auto_link_enabled"],
            "review_only": fsr["review_only"],
            "results_count": len(fsr["results"]),
        }

        final_db = db_vector_summary(engine, site)
        assert len(final_db["models"]) == 2
        assert (
            final_db["models"][0]["fingerprint"] != final_db["models"][1]["fingerprint"]
        )
        assert all(
            m["dimensions"] == 1280 and m["vector_count"] == len(seed["tracks"])
            for m in final_db["models"]
        )
        report["database"] = final_db
        report["media_cache_bytes"] = sum(
            p.stat().st_size for p in MEDIA_ROOT.rglob("*") if p.is_file()
        )
        report["status"] = "PASS"
        OUT_JSON.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
    finally:
        stop_proc(wk_proc, wk_log)
        stop_proc(api_proc, api_log)
        if created_junction:
            remove_junction(reg_link)


if __name__ == "__main__":
    main()
