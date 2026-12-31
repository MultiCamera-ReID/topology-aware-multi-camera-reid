"""Phase 5C live verification: rollback rehearsal, lease/failure recovery,
deferred Phase 5B checks (too_fast, text/combined live, tree RSS), and
controlled sequential benchmarks against isolated PostgreSQL + pgvector.

Never modifies original dev databases, Docker volumes, verified Phase 5B
evidence, or artifacts/replay05/registry/.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import numpy as np
from PIL import Image
from sqlalchemy import create_engine, text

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

WORK_DIR = Path("artifacts/epoch5_phase5c").resolve()
ARCHIVE_ROOT = WORK_DIR / "live_archive"
MEDIA_ROOT = WORK_DIR / "live_media"
LOG_DIR = WORK_DIR / "logs"
OUT_JSON = WORK_DIR / "phase5c_verification.json"

CONFLICT_REASONS = {
    "too_fast",
    "blocked_path",
    "non_overlapping",
    "travel_bounds",
    "overlap_conflict",
}


def free_ram_gb() -> float:
    out = subprocess.check_output(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory",
        ],
        text=True,
    ).strip()
    return round(int(out) / (1024 * 1024), 2)


def tree_rss_mib(root_pid: int) -> dict:
    """Sum WorkingSetSize across root_pid and all descendant processes."""
    ps = (
        "Get-CimInstance Win32_Process "
        "| Select-Object ProcessId,ParentProcessId,WorkingSetSize "
        "| ConvertTo-Json -Compress"
    )
    try:
        raw = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps], text=True
        ).strip()
        procs = json.loads(raw)
        if isinstance(procs, dict):
            procs = [procs]
        by_parent: dict[int, list[dict]] = {}
        by_pid: dict[int, dict] = {}
        for p in procs:
            pid = int(p["ProcessId"])
            ppid = int(p["ParentProcessId"])
            by_pid[pid] = p
            by_parent.setdefault(ppid, []).append(p)
        visited: set[int] = set()
        queue = [root_pid]
        total_bytes = 0
        while queue:
            cur = queue.pop(0)
            if cur in visited or cur not in by_pid:
                continue
            visited.add(cur)
            ws = by_pid[cur].get("WorkingSetSize") or 0
            total_bytes += int(ws)
            for child in by_parent.get(cur, []):
                queue.append(int(child["ProcessId"]))
        return {
            "launcher_pid": root_pid,
            "process_count": len(visited),
            "total_mib": round(total_bytes / (1024 * 1024), 1),
        }
    except Exception as exc:
        return {"launcher_pid": root_pid, "error": str(exc), "total_mib": None}


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_junction(link: Path, target: Path) -> None:
    if os.path.lexists(link):
        cur = os.path.normcase(os.readlink(link)).removeprefix("\\\\?\\")
        want = os.path.normcase(os.path.abspath(target))
        if cur != want:
            raise RuntimeError(f"Unexpected existing {link} target: {cur}")
        return
    subprocess.run(
        ["cmd", "/c", "mklink", "/J", os.path.abspath(link), os.path.abspath(target)],
        check=True,
        stdout=subprocess.DEVNULL,
    )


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
        time.sleep(0.25)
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
    client: httpx.Client, site: str, work_req_id: str, timeout_s: int = 180
) -> dict:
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
        if counts.get("complete", 0) == total:
            return body
        time.sleep(0.5)
    raise TimeoutError(f"Work request did not complete in {timeout_s}s")


def stats_ms(values: list[float]) -> dict:
    s = sorted(values)
    p95_idx = min(len(s) - 1, max(0, int(np.ceil(0.95 * len(s))) - 1))
    return {
        "n": len(s),
        "min_ms": round(s[0], 2),
        "median_ms": round(statistics.median(s), 2),
        "p95_ms": round(s[p95_idx], 2),
        "max_ms": round(s[-1], 2),
    }


def _seed_site(
    engine,
    prefix: str,
    selected_tracks: list[dict],
    crop_lookup: dict[str, Path],
    tracking_fp: str,
    *,
    non_overlapping_too_fast: bool = False,
) -> dict:
    t0 = datetime(2026, 1, 3, 10, 0, tzinfo=UTC)
    t1 = t0 + timedelta(minutes=5)
    site_name = f"{prefix}-{secrets.token_hex(4)}"
    rec_files: dict[int, tuple[str, int, int, str]] = {}
    file_digests: dict[str, str] = {}

    for cam in (1, 2):
        folder = ARCHIVE_ROOT / f"{prefix}_cam{cam}"
        folder.mkdir(parents=True, exist_ok=True)
        rel_key = f"{prefix}_cam{cam}/{prefix}_cam_{cam}.mp4"
        fp_path = ARCHIVE_ROOT / rel_key
        payload = f"{prefix}-placeholder-cam-{cam}\n".encode()
        fp_path.write_bytes(payload)
        st = fp_path.stat()
        sha = file_sha256(fp_path)
        rec_files[cam] = (rel_key, st.st_size, st.st_mtime_ns, sha)
        file_digests[str(fp_path)] = sha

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
                        "channel_paths": {
                            "1": f"{prefix}_cam1",
                            "2": f"{prefix}_cam2",
                        },
                    }
                ),
            },
        )
        cams: dict[int, str] = {}
        segs: dict[int, str] = {}
        tracking_works: dict[int, str] = {}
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
                    "VALUES (:s, :src, :r, :b, :fp, 1, 1000000, 'phase5c-v1', :t0, :t1) "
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
                    "VALUES (:s, :seg, 'tracking', :fp, 'complete', 1, 0, :cnt) "
                    "RETURNING id"
                ),
                {
                    "s": site_id,
                    "seg": seg_id,
                    "fp": tracking_fp,
                    "cnt": max(1, len(selected_tracks) // 2),
                },
            )
            cams[cam] = str(cid)
            segs[cam] = str(seg_id)
            tracking_works[cam] = str(work_id)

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

        query_jpeg_path = None
        seeded_tracks = []
        for idx, tr in enumerate(selected_tracks):
            cam = int(tr["camera"])
            if non_overlapping_too_fast and idx == 0:
                start_us, end_us = 0, 2_000_000
            elif non_overlapping_too_fast and idx == 1:
                # Strictly non-overlapping: gap = 3.0s < 15.0s minimum travel time.
                start_us, end_us = 5_000_000, 7_000_000
            else:
                start_us = idx * 35_000_000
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
                locator = f"v2_media/{site_id}/phase5c/{tr['key']}-{c_i}.jpg"
                dest = MEDIA_ROOT / str(site_id) / "phase5c" / f"{tr['key']}-{c_i}.jpg"
                dest.parent.mkdir(parents=True, exist_ok=True)
                with Image.open(src_png) as img:
                    img.convert("RGB").save(dest, format="JPEG", quality=92)
                file_digests[str(dest)] = file_sha256(dest)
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
                    "start_us": start_us,
                    "end_us": end_us,
                }
            )

    return {
        "site_id": str(site_id),
        "site_name": site_name,
        "cameras": cams,
        "segments": segs,
        "tracking_works": tracking_works,
        "tracking_fp": tracking_fp,
        "starts_at": t0.isoformat().replace("+00:00", "Z"),
        "ends_at": t1.isoformat().replace("+00:00", "Z"),
        "tracks": seeded_tracks,
        "query_jpeg": str(query_jpeg_path),
        "recording_fingerprints": {str(k): v[3] for k, v in rec_files.items()},
        "file_digests": file_digests,
    }


def vector_snapshot(engine, site_id: str) -> dict:
    with engine.connect() as conn:
        models = (
            conn.execute(
                text(
                    "SELECT id::text, fingerprint, dimensions, preprocessing, metric "
                    "FROM archive_model_versions WHERE site_id=:s ORDER BY fingerprint, preprocessing"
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
            sem_count = conn.scalar(
                text(
                    "SELECT count(*) FROM archive_semantic_vectors "
                    "WHERE site_id=:s AND model_id=:m"
                ),
                {"s": UUID(site_id), "m": UUID(m["id"])},
            )
            h = hashlib.sha256()
            norms = []
            for owner_id, raw in vecs:
                arr = np.fromstring(raw.strip("[]"), sep=",", dtype=np.float32)
                norms.append(float(np.linalg.norm(arr)))
                h.update(owner_id.encode())
                h.update(np.round(arr, 6).tobytes())
            per_model.append(
                {
                    "fingerprint": m["fingerprint"],
                    "dimensions": m["dimensions"],
                    "preprocessing": m["preprocessing"],
                    "metric": m["metric"],
                    "appearance_count": len(vecs),
                    "semantic_count": int(sem_count or 0),
                    "min_norm": round(min(norms), 6) if norms else None,
                    "max_norm": round(max(norms), 6) if norms else None,
                    "embedding_checksum": h.hexdigest() if vecs else None,
                }
            )
        work_counts = {
            f"{r.stage}:{r.state}": int(r.cnt)
            for r in conn.execute(
                text(
                    "SELECT stage, state, count(*) AS cnt FROM archive_feature_work "
                    "WHERE site_id=:s GROUP BY stage, state"
                ),
                {"s": UUID(site_id)},
            )
        }
        alembic = conn.scalar(text("SELECT version_num FROM alembic_version"))
        pgvec = conn.scalar(
            text("SELECT extversion FROM pg_extension WHERE extname='vector'")
        )
        db_bytes = conn.scalar(text("SELECT pg_database_size(current_database())"))
    return {
        "alembic": alembic,
        "pgvector": pgvec,
        "models": per_model,
        "work_counts": dict(sorted(work_counts.items())),
        "database_bytes": int(db_bytes),
    }


def run_search(
    client: httpx.Client,
    site: str,
    cameras: list[str],
    start: str,
    end: str,
    *,
    prompt: str = "",
    query_jpeg: Path | None = None,
) -> tuple[str, dict, dict, float, float]:
    headers: dict[str, str] = {}
    if query_jpeg is not None:
        session_key = secrets.token_urlsafe(32)
        r = client.put(
            f"/v2/sites/{site}/search-photo",
            content=query_jpeg.read_bytes(),
            headers={
                "Content-Type": "image/jpeg",
                "x-photo-session": session_key,
                "x-photo-crop": "full",
                "x-photo-filename": "query.jpg",
            },
        )
        r.raise_for_status()
        headers = {
            "x-photo-session": session_key,
            "x-photo-reference": r.json()["reference"],
        }

    plan_resp = client.post(
        f"/v2/sites/{site}/search-plans",
        json={
            "prompt": prompt,
            "camera_ids": cameras,
            "coverage_window": {"start": start, "end": end},
        },
        headers=headers,
    )
    plan_resp.raise_for_status()
    plan_body = plan_resp.json()
    if plan_body.get("status") not in {"ready", "ready_with_gaps"}:
        raise RuntimeError(f"Search plan not ready: {plan_body}")
    plan_id = plan_body["processing"]["id"]

    sub_resp = client.post(
        f"/v2/sites/{site}/search-plans/{plan_id}/submit",
        headers={**headers, "Idempotency-Key": f"p5c-{secrets.token_hex(6)}"},
    )
    sub_resp.raise_for_status()
    req_id = sub_resp.json()["id"]

    t0 = time.perf_counter()
    res = client.get(
        f"/v2/sites/{site}/search-requests/{req_id}/results", headers=headers
    )
    cold_ms = (time.perf_counter() - t0) * 1000.0
    res.raise_for_status()

    t1 = time.perf_counter()
    res2 = client.get(
        f"/v2/sites/{site}/search-requests/{req_id}/results", headers=headers
    )
    warm_ms = (time.perf_counter() - t1) * 1000.0
    res2.raise_for_status()
    return req_id, res.json(), res2.json(), round(cold_ms, 2), round(warm_ms, 2)


def ranking_sig(sr: dict) -> list[tuple[str, float]]:
    return [
        (r["track_id"], round(float(r.get("score", r.get("similarity", 0.0))), 5))
        for r in sr["results"]
    ]


def bench_pg_vector_sql(engine, site_id: str, model_fp: str, n: int = 5) -> dict:
    times = []
    with engine.connect() as conn:
        vec = conn.scalar(
            text(
                "SELECT v.embedding::text FROM archive_appearance_vectors v "
                "JOIN archive_model_versions mv ON mv.id=v.model_id AND mv.site_id=v.site_id "
                "WHERE v.site_id=:s AND mv.fingerprint=:fp LIMIT 1"
            ),
            {"s": UUID(site_id), "fp": model_fp},
        )
        for _ in range(n):
            t0 = time.perf_counter()
            conn.execute(
                text(
                    "SELECT v.owner_id, 1 - (v.embedding <=> CAST(:q AS vector)) AS sim "
                    "FROM archive_appearance_vectors v "
                    "JOIN archive_model_versions mv ON mv.id=v.model_id AND mv.site_id=v.site_id "
                    "WHERE v.site_id=:s AND mv.fingerprint=:fp ORDER BY sim DESC LIMIT 20"
                ),
                {"s": UUID(site_id), "fp": model_fp, "q": vec},
            ).all()
            times.append((time.perf_counter() - t0) * 1000.0)
    return stats_ms(times)


def run_journey_review(
    client: httpx.Client,
    site: str,
    req_id: str,
    sr: dict,
    cams: list[str],
    start: str,
    end: str,
) -> dict:
    top_media = sr["results"][0]["media_id"]
    jp = client.post(
        f"/v2/sites/{site}/search-requests/{req_id}/journey-plans",
        json={
            "media_id": top_media,
            "camera_ids": cams,
            "window": {
                "start": start.replace("Z", ""),
                "end": end.replace("Z", ""),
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

    rv2 = client.put(
        f"/v2/sites/{site}/search-requests/{req_id}/journeys/{jid}/review",
        json={"version": 1, "decisions": {c1: "rejected"}},
    )
    rv2.raise_for_status()
    assert rv2.json()["version"] == 2
    return {
        "journey_id": jid,
        "policy_identity": jbody["result"]["policy_identity"],
        "auto_link_enabled": jbody["result"]["auto_link_enabled"],
        "review_only": jbody["result"]["review_only"],
        "candidates": len(cands),
        "topology_reasons": sorted({str(c.get("topology_reason")) for c in cands}),
        "kept_decision": {c1: "rejected"},
    }


def run_recovery_checks(engine, rec_seed: dict, e5_features: dict) -> dict:
    """Phase 5C-3: expired lease, stale worker, bad vectors, duplicate publish,
    and API restart while pending work stays pinned."""
    site = rec_seed["site_id"]
    cam_list = list(rec_seed["cameras"].values())
    results: dict = {}

    api_proc, api_log, _ = start_api(
        18001, EPOCH5_ID, POLICY_YAML, LOG_DIR / "api_5c3_recovery.log"
    )
    try:
        client = httpx.Client(base_url="http://127.0.0.1:18001", timeout=60.0)
        wp = client.post(
            f"/v2/sites/{site}/work-plans",
            json={
                "camera_ids": cam_list,
                "starts_at": rec_seed["starts_at"],
                "ends_at": rec_seed["ends_at"],
                "features": {
                    "tracking": e5_features["tracking"],
                    "appearance": e5_features["appearance"],
                },
            },
        )
        wp.raise_for_status()
        ws = client.post(
            f"/v2/sites/{site}/work-plans/{wp.json()['id']}/submit",
            headers={"Idempotency-Key": f"rec-{secrets.token_hex(4)}"},
        )
        ws.raise_for_status()
        assert vector_snapshot(engine, site)["models"] == []

        # Claim as worker-A (attempt 1)
        c1 = client.post(
            "/v2/processing/claim",
            json={"worker_id": "phase5c-worker-A", "lease_seconds": 60},
        )
        c1.raise_for_status()
        w1 = c1.json()["work"]
        assert w1 is not None and w1["site_id"] == site and w1["attempt"] == 1
        work_id = w1["work_id"]
        assert vector_snapshot(engine, site)["models"] == []
        results["partial_vectors_while_leased"] = 0

        # Expire lease (simulate worker-A crash during encoding)
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE archive_feature_work SET expires=clock_timestamp()-interval '10 minutes' "
                    "WHERE id=:w"
                ),
                {"w": UUID(work_id)},
            )
        # Re-claim as worker-B (attempt 2)
        c2 = client.post(
            "/v2/processing/claim",
            json={"worker_id": "phase5c-worker-B", "lease_seconds": 120},
        )
        c2.raise_for_status()
        w2 = c2.json()["work"]
        assert w2 is not None and w2["work_id"] == work_id and w2["attempt"] == 2
        results["expired_lease_reclaimed_attempt"] = w2["attempt"]

        # Lookup exact track IDs for this segment's tracking work
        with engine.connect() as conn:
            track_ids = [
                str(r)
                for r in conn.execute(
                    text(
                        "SELECT t.id FROM archive_tracks t "
                        "JOIN archive_work_dependencies d ON d.site_id=t.site_id AND d.prerequisite_work_id=t.work_id "
                        "WHERE d.site_id=:s AND d.work_id=:w ORDER BY t.id"
                    ),
                    {"s": UUID(site), "w": UUID(work_id)},
                ).scalars()
            ]
        assert len(track_ids) >= 1
        unit_vec = [1.0] + [0.0] * 1279
        valid_payload = {
            "worker_id": "phase5c-worker-B",
            "attempt": 2,
            "model_id": EPOCH5_ID,
            "preprocessing": "clip-reid-stage2-cls-proj-v1",
            "items": [[tid, unit_vec] for tid in track_ids],
        }

        # Stale worker-A rejected
        r_stale = client.post(
            f"/v2/processing/{work_id}/appearance",
            json={**valid_payload, "worker_id": "phase5c-worker-A", "attempt": 1},
        )
        assert r_stale.status_code == 409
        results["stale_worker_status"] = r_stale.status_code

        # Wrong dim (512) rejected
        r_dim = client.post(
            f"/v2/processing/{work_id}/appearance",
            json={**valid_payload, "items": [[track_ids[0], [1.0] + [0.0] * 511]]},
        )
        assert r_dim.status_code == 422
        results["wrong_dim_status"] = r_dim.status_code

        # Non-unit vector rejected
        r_norm = client.post(
            f"/v2/processing/{work_id}/appearance",
            json={**valid_payload, "items": [[track_ids[0], [2.0] + [0.0] * 1279]]},
        )
        assert r_norm.status_code == 422
        results["non_unit_norm_status"] = r_norm.status_code

        # Wrong model_id rejected
        r_mod = client.post(
            f"/v2/processing/{work_id}/appearance",
            json={**valid_payload, "model_id": "a" * 64},
        )
        assert r_mod.status_code == 409
        results["wrong_model_status"] = r_mod.status_code

        # Wrong preprocessing rejected
        r_pre = client.post(
            f"/v2/processing/{work_id}/appearance",
            json={**valid_payload, "preprocessing": "wrong-prep-v1"},
        )
        assert r_pre.status_code == 409
        results["wrong_preprocessing_status"] = r_pre.status_code

        # Foreign track ID rejected (rolls back nested transaction -> 0 vectors)
        r_for = client.post(
            f"/v2/processing/{work_id}/appearance",
            json={**valid_payload, "items": [[str(uuid4()), unit_vec]]},
        )
        assert r_for.status_code == 409
        results["foreign_track_status"] = r_for.status_code
        assert vector_snapshot(engine, site)["models"] == []

        # Clean valid completion
        r_ok = client.post(f"/v2/processing/{work_id}/appearance", json=valid_payload)
        assert r_ok.status_code == 200 and r_ok.json()["state"] == "complete"
        results["resumed_complete_count"] = r_ok.json()["vector_count"]

        # Duplicate completion rejected
        r_dup = client.post(f"/v2/processing/{work_id}/appearance", json=valid_payload)
        assert r_dup.status_code == 409
        results["duplicate_publish_status"] = r_dup.status_code
        snap_after = vector_snapshot(engine, site)
        assert snap_after["models"][0]["appearance_count"] == len(track_ids)

        # Verify second segment's pending work remains pinned across API restart + default switch
        with engine.connect() as conn:
            pending_fp_before = conn.scalar(
                text(
                    "SELECT fingerprint FROM archive_feature_work "
                    "WHERE site_id=:s AND stage='appearance' AND id<>:w LIMIT 1"
                ),
                {"s": UUID(site), "w": UUID(work_id)},
            )
        client.close()
    finally:
        stop_proc(api_proc, api_log)

    # Restart API switched to base and confirm pending work stays pinned
    api_proc, api_log, _ = start_api(
        18000, "base", POLICY_YAML, LOG_DIR / "api_5c3_restart_base.log"
    )
    try:
        with engine.connect() as conn:
            pending_fp_after = conn.scalar(
                text(
                    "SELECT fingerprint FROM archive_feature_work "
                    "WHERE site_id=:s AND stage='appearance' AND id<>:w LIMIT 1"
                ),
                {"s": UUID(site), "w": UUID(work_id)},
            )
            # Mark disposable pending work cancelled/complete-cleanup so no stray queue blocks later runs
            conn.execute(
                text("UPDATE archive_request_work SET active=false WHERE site_id=:s"),
                {"s": UUID(site)},
            )
        assert pending_fp_before == pending_fp_after == e5_features["appearance"]
        results["in_flight_pinned_after_default_switch"] = True
        results["pending_fingerprint"] = pending_fp_after
    finally:
        stop_proc(api_proc, api_log)

    with engine.begin() as conn:
        conn.execute(
            text("UPDATE archive_request_work SET active=false WHERE site_id=:s"),
            {"s": UUID(site)},
        )
    return results


def run_failure_simulations(rb_site: str, e5_req_id: str) -> dict:
    """Phase 5C-4: disposable registry + malformed policy simulations.
    Never touches artifacts/replay05/registry."""
    sys.path.insert(0, str(Path.cwd()))
    from app.association import policy as pol
    from app.reid import registry

    out: dict = {}
    with tempfile.TemporaryDirectory(prefix="scout_p5c_reg_") as td:
        tmp = Path(td)
        # 1. Missing policy YAML over live HTTP
        api_p, api_l, _ = start_api(
            18001, EPOCH5_ID, "", LOG_DIR / "api_5c4_missing_policy.log"
        )
        try:
            r = httpx.get(
                f"http://127.0.0.1:18001/v2/sites/{rb_site}/search-requests/{e5_req_id}/results",
                timeout=30.0,
            )
            assert r.status_code == 503
            out["http_missing_policy"] = r.status_code
        finally:
            stop_proc(api_p, api_l)

        # 2. Malformed YAML policy over live HTTP
        bad_yaml = tmp / "bad.yaml"
        bad_yaml.write_text("policies: [unclosed\n", encoding="utf-8")
        api_p, api_l, _ = start_api(
            18001, EPOCH5_ID, str(bad_yaml), LOG_DIR / "api_5c4_malformed_policy.log"
        )
        try:
            r = httpx.get(
                f"http://127.0.0.1:18001/v2/sites/{rb_site}/search-requests/{e5_req_id}/results",
                timeout=30.0,
            )
            assert r.status_code == 503
            out["http_malformed_policy"] = r.status_code
        finally:
            stop_proc(api_p, api_l)

        # 3. Missing candidate model entry in policy YAML over live HTTP
        empty_yaml = tmp / "empty.yaml"
        empty_yaml.write_text("policies: {}\n", encoding="utf-8")
        api_p, api_l, _ = start_api(
            18001, EPOCH5_ID, str(empty_yaml), LOG_DIR / "api_5c4_no_entry_policy.log"
        )
        try:
            r = httpx.get(
                f"http://127.0.0.1:18001/v2/sites/{rb_site}/search-requests/{e5_req_id}/results",
                timeout=30.0,
            )
            assert r.status_code == 503
            out["http_missing_model_policy_entry"] = r.status_code
        finally:
            stop_proc(api_p, api_l)

        # 4. Disposable registry failure checks (zero touch to replay05!)
        orig_store = registry.STORE
        reg_dir = tmp / "encoders"
        reg_dir.mkdir()
        try:
            registry.STORE = reg_dir
            registry._archive_digest.cache_clear()
            base = registry.model_config()
            fake_weights = b"valid-disposable-weights-v1"
            good_sha = hashlib.sha256(fake_weights).hexdigest()
            cfg = registry.tuned_config(
                base, {"kind": "stage2", "archive_sha256": good_sha}
            )
            mid = registry.fingerprint(cfg)

            # Missing model dir
            try:
                registry.verified_model(mid)
                raise AssertionError("Expected missing model error")
            except ValueError:
                out["missing_model_rejected"] = True

            # Missing visual.npz
            m_dir = reg_dir / mid
            m_dir.mkdir()
            (m_dir / "model.json").write_text(json.dumps(cfg), encoding="utf-8")
            try:
                registry.verified_model(mid)
                raise AssertionError("Expected missing visual.npz error")
            except ValueError:
                out["missing_npz_rejected"] = True

            # Corrupted archive / bad checksum
            (m_dir / "visual.npz").write_bytes(b"corrupted-bytes")
            try:
                registry.verified_model(mid)
                raise AssertionError("Expected corrupted archive error")
            except ValueError:
                out["corrupted_archive_rejected"] = True

            # Wrong model fingerprint ID
            try:
                registry.verified_model("b" * 64)
                raise AssertionError("Expected wrong fingerprint error")
            except ValueError:
                out["wrong_fingerprint_rejected"] = True

            # Valid disposable restore succeeds
            (m_dir / "visual.npz").write_bytes(fake_weights)
            registry._archive_digest.cache_clear()
            restored = registry.verified_model(mid)
            assert registry.fingerprint(restored) == mid
            out["recovery_after_restore"] = True

            # Stale cache detection: mutate file content with new bytes
            (m_dir / "visual.npz").write_bytes(b"tampered-after-cache-v2")
            try:
                registry.verified_model(mid)
                raise AssertionError("Expected tampered archive error")
            except ValueError:
                out["stale_cache_tamper_rejected"] = True

            # Policy mismatch check
            p_obj = pol.load_policy(Path(POLICY_YAML), EPOCH5_ID)
            try:
                p_obj.check_model(registry.fingerprint(base))
                raise AssertionError("Expected model-policy mismatch")
            except ValueError:
                out["incompatible_model_policy_rejected"] = True
        finally:
            registry.STORE = orig_store
            registry._archive_digest.cache_clear()

    return out


def main() -> None:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    if MEDIA_ROOT.exists():
        shutil.rmtree(MEDIA_ROOT)
    MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
    if ARCHIVE_ROOT.exists():
        shutil.rmtree(ARCHIVE_ROOT)
    ARCHIVE_ROOT.mkdir(parents=True, exist_ok=True)

    engine = create_engine(DB_URL, pool_pre_ping=True)
    reg_link = Path("artifacts/encoders")
    ensure_junction(reg_link, Path("artifacts/replay05/registry"))

    api_proc = api_log = wk_proc = wk_log = None
    report: dict = {
        "schema": "epoch5-phase5c-v1",
        "database": DB_NAME,
        "port": DB_PORT,
        "initial_free_ram_gb": free_ram_gb(),
    }
    try:
        fix = json.loads(
            Path("artifacts/epoch5_phase4/fixtures/pilot_2cam.json").read_text(
                encoding="utf-8"
            )
        )
        crop_lookup = {c["rel_path"]: Path(c["abs_path"]) for c in fix["crops"]}
        by_pid_cam: dict[int, dict[int, list[dict]]] = {}
        for t in fix["tracks"]:
            if t["gt_pid"] is not None:
                by_pid_cam.setdefault(t["gt_pid"], {}).setdefault(
                    t["camera"], []
                ).append(t)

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

        sys.path.insert(0, str(Path.cwd()))
        from app.api.search_plans import _features

        os.environ["ARCHIVE_REID_MODEL"] = "base"
        fr_features = _features()
        os.environ["ARCHIVE_REID_MODEL"] = EPOCH5_ID
        e5_features = _features()
        assert fr_features["tracking"] == e5_features["tracking"]

        rb_seed = _seed_site(
            engine,
            "phase5c-rb",
            selected,
            crop_lookup,
            fr_features["tracking"],
            non_overlapping_too_fast=True,
        )
        site = rb_seed["site_id"]
        cams = list(rb_seed["cameras"].values())
        q_jpg = Path(rb_seed["query_jpeg"])

        # ------------------------------------------------------------------
        # STAGE 1: FROZEN BASELINE (18000)
        # ------------------------------------------------------------------
        api_proc, api_log, s1_api_s = start_api(
            18000, "base", POLICY_YAML, LOG_DIR / "api_s1_frozen.log"
        )
        wk_proc, wk_log = start_worker(18000, LOG_DIR / "wk_s1_frozen.log")
        client = httpx.Client(base_url="http://127.0.0.1:18000", timeout=120.0)

        wp = client.post(
            f"/v2/sites/{site}/work-plans",
            json={
                "camera_ids": cams,
                "starts_at": rb_seed["starts_at"],
                "ends_at": rb_seed["ends_at"],
                "features": {
                    "tracking": fr_features["tracking"],
                    "appearance": fr_features["appearance"],
                },
            },
        )
        wp.raise_for_status()
        ws = client.post(
            f"/v2/sites/{site}/work-plans/{wp.json()['id']}/submit",
            headers={"Idempotency-Key": f"s1-fr-{secrets.token_hex(4)}"},
        )
        ws.raise_for_status()
        t_idx = time.perf_counter()
        wait_work_complete(client, site, ws.json()["id"])
        s1_index_s = round(time.perf_counter() - t_idx, 2)

        fr_req_id, fr_sr, _, fr_cold_ms, fr_warm_ms = run_search(
            client,
            site,
            cams,
            rb_seed["starts_at"],
            rb_seed["ends_at"],
            query_jpeg=q_jpg,
        )
        assert fr_sr["appearance_policy"].startswith("frozen-default-v1:")
        assert fr_sr["auto_link_enabled"] is True
        fr_too_fast_pairs = sum(
            1
            for p in fr_sr["association"]["candidate_pairs"]
            if p.get("topology_reason") == "too_fast"
        )
        fr_j = run_journey_review(
            client,
            site,
            fr_req_id,
            fr_sr,
            cams,
            rb_seed["starts_at"],
            rb_seed["ends_at"],
        )
        s1_snap = vector_snapshot(engine, site)
        s1_rss_api = tree_rss_mib(api_proc.pid)
        s1_rss_wk = tree_rss_mib(wk_proc.pid)
        client.close()
        stop_proc(wk_proc, wk_log)
        wk_proc = wk_log = None
        stop_proc(api_proc, api_log)
        api_proc = api_log = None

        report["baseline_snapshot"] = {
            "site_name": rb_seed["site_name"],
            "api_startup_s": round(s1_api_s, 2),
            "indexing_elapsed_s": s1_index_s,
            "cold_search_ms": fr_cold_ms,
            "warm_replay_ms": fr_warm_ms,
            "track_ids": [t["track_id"] for t in rb_seed["tracks"]],
            "recording_fingerprints": rb_seed["recording_fingerprints"],
            "file_count_digested": len(rb_seed["file_digests"]),
            "db": s1_snap,
            "frozen_policy": fr_sr["appearance_policy"],
            "frozen_ranking": ranking_sig(fr_sr),
            "frozen_too_fast_pairs": fr_too_fast_pairs,
            "frozen_journey": fr_j,
        }

        # ------------------------------------------------------------------
        # STAGE 2: SWITCH TO EPOCH 5 (18001)
        # ------------------------------------------------------------------
        t_sw = time.perf_counter()
        api_proc, api_log, s2_api_s = start_api(
            18001, EPOCH5_ID, POLICY_YAML, LOG_DIR / "api_s2_epoch5.log"
        )
        wk_proc, wk_log = start_worker(18001, LOG_DIR / "wk_s2_epoch5.log")
        client = httpx.Client(base_url="http://127.0.0.1:18001", timeout=120.0)

        wp = client.post(
            f"/v2/sites/{site}/work-plans",
            json={
                "camera_ids": cams,
                "starts_at": rb_seed["starts_at"],
                "ends_at": rb_seed["ends_at"],
                "features": {
                    "tracking": e5_features["tracking"],
                    "appearance": e5_features["appearance"],
                },
            },
        )
        wp.raise_for_status()
        ws = client.post(
            f"/v2/sites/{site}/work-plans/{wp.json()['id']}/submit",
            headers={"Idempotency-Key": f"s2-e5-{secrets.token_hex(4)}"},
        )
        ws.raise_for_status()
        t_idx = time.perf_counter()
        wait_work_complete(client, site, ws.json()["id"])
        s2_index_s = round(time.perf_counter() - t_idx, 2)

        e5_req_id, e5_sr, _, e5_cold_ms, e5_warm_ms = run_search(
            client,
            site,
            cams,
            rb_seed["starts_at"],
            rb_seed["ends_at"],
            query_jpeg=q_jpg,
        )
        assert e5_sr["appearance_policy"].startswith("epoch5-conservative-v1:")
        assert e5_sr["auto_link_enabled"] is False
        assert e5_sr["review_only"] is True
        assert e5_sr["association"]["appearance_links"] == 0
        assert e5_sr["association"]["topology_links"] == 0
        assert len({r["appearance_group"] for r in e5_sr["results"]}) == len(
            e5_sr["results"]
        )
        e5_too_fast_pairs = sum(
            1
            for p in e5_sr["association"]["candidate_pairs"]
            if p.get("topology_reason") == "too_fast"
        )
        e5_j = run_journey_review(
            client,
            site,
            e5_req_id,
            e5_sr,
            cams,
            rb_seed["starts_at"],
            rb_seed["ends_at"],
        )
        # Reopen Stage 1 Frozen historical search + journey while running Epoch 5
        reopen_fr = client.get(f"/v2/sites/{site}/search-requests/{fr_req_id}/results")
        reopen_fr.raise_for_status()
        assert reopen_fr.json()["saved_review"] is True
        assert reopen_fr.json()["appearance_policy"] == fr_sr["appearance_policy"]
        reopen_fr_j = client.get(
            f"/v2/sites/{site}/search-requests/{fr_req_id}/journeys/{fr_j['journey_id']}"
        )
        reopen_fr_j.raise_for_status()
        assert reopen_fr_j.json()["version"] == 2
        assert reopen_fr_j.json()["decisions"] == fr_j["kept_decision"]

        s2_snap = vector_snapshot(engine, site)
        assert s2_snap["work_counts"].get("tracking:complete") == s1_snap[
            "work_counts"
        ].get("tracking:complete")
        s2_rss_api = tree_rss_mib(api_proc.pid)
        s2_rss_wk = tree_rss_mib(wk_proc.pid)
        s2_switch_s = round(time.perf_counter() - t_sw, 2)
        client.close()
        stop_proc(wk_proc, wk_log)
        wk_proc = wk_log = None
        stop_proc(api_proc, api_log)
        api_proc = api_log = None

        report["stage2_epoch5"] = {
            "switch_and_index_s": s2_switch_s,
            "api_startup_s": round(s2_api_s, 2),
            "indexing_elapsed_s": s2_index_s,
            "cold_search_ms": e5_cold_ms,
            "warm_replay_ms": e5_warm_ms,
            "policy_identity": e5_sr["appearance_policy"],
            "auto_link_enabled": e5_sr["auto_link_enabled"],
            "review_only": e5_sr["review_only"],
            "unique_groups": len({r["appearance_group"] for r in e5_sr["results"]}),
            "too_fast_pairs": e5_too_fast_pairs,
            "journey": e5_j,
            "epoch5_ranking": ranking_sig(e5_sr),
            "frozen_history_preserved": True,
            "api_tree_rss": s2_rss_api,
            "worker_tree_rss": s2_rss_wk,
            "db": s2_snap,
        }

        # ------------------------------------------------------------------
        # STAGE 3: ROLLBACK TO FROZEN (18000) + BENCHMARKS
        # ------------------------------------------------------------------
        t_rb = time.perf_counter()
        api_proc, api_log, s3_api_s = start_api(
            18000, "base", POLICY_YAML, LOG_DIR / "api_s3_frozen_rollback.log"
        )
        wk_proc, wk_log = start_worker(18000, LOG_DIR / "wk_s3_frozen_rollback.log")
        client = httpx.Client(base_url="http://127.0.0.1:18000", timeout=120.0)
        # First fresh search loads Frozen weights and warms worker
        rb_fr_req, rb_fr_sr, _, rb_fr_cold_ms, _ = run_search(
            client,
            site,
            cams,
            rb_seed["starts_at"],
            rb_seed["ends_at"],
            query_jpeg=q_jpg,
        )
        rollback_duration_s = round(time.perf_counter() - t_rb, 2)
        assert rb_fr_sr["appearance_policy"] == fr_sr["appearance_policy"]
        assert rb_fr_sr["auto_link_enabled"] is True
        assert ranking_sig(rb_fr_sr) == ranking_sig(fr_sr)

        # Reopen historical Epoch 5 search while rolled back to Frozen (policy YAML still mounted)
        reopen_e5_on_base = client.get(
            f"/v2/sites/{site}/search-requests/{e5_req_id}/results"
        )
        reopen_e5_on_base.raise_for_status()
        assert reopen_e5_on_base.json()["saved_review"] is True
        assert (
            reopen_e5_on_base.json()["appearance_policy"] == e5_sr["appearance_policy"]
        )
        assert reopen_e5_on_base.json()["review_only"] is True
        reopen_e5_j = client.get(
            f"/v2/sites/{site}/search-requests/{e5_req_id}/journeys/{e5_j['journey_id']}"
        )
        reopen_e5_j.raise_for_status()
        assert reopen_e5_j.json()["version"] == 2
        assert reopen_e5_j.json()["decisions"] == e5_j["kept_decision"]

        # Controlled warm benchmarks (Frozen)
        fr_fresh_ms = []
        fr_replay_ms = []
        for _ in range(5):
            _, _, _, fresh, replay = run_search(
                client,
                site,
                cams,
                rb_seed["starts_at"],
                rb_seed["ends_at"],
                query_jpeg=q_jpg,
            )
            fr_fresh_ms.append(fresh)
            fr_replay_ms.append(replay)
        s3_snap = vector_snapshot(engine, site)
        assert s3_snap["models"] == s2_snap["models"]
        assert s3_snap["work_counts"] == s2_snap["work_counts"]
        s3_rss_api = tree_rss_mib(api_proc.pid)
        s3_rss_wk = tree_rss_mib(wk_proc.pid)
        client.close()
        stop_proc(wk_proc, wk_log)
        wk_proc = wk_log = None
        stop_proc(api_proc, api_log)
        api_proc = api_log = None

        fr_sql_ms = bench_pg_vector_sql(
            engine, site, s1_snap["models"][0]["fingerprint"]
        )
        report["stage3_rollback_frozen"] = {
            "rollback_to_first_search_s": rollback_duration_s,
            "api_startup_s": round(s3_api_s, 2),
            "frozen_index_reused": True,
            "ranking_exact_match_to_stage1": True,
            "epoch5_history_accessible_pinned": True,
            "cold_fresh_ms": rb_fr_cold_ms,
            "warm_fresh_search": stats_ms(fr_fresh_ms),
            "warm_replay": stats_ms(fr_replay_ms),
            "pgvector_sql": fr_sql_ms,
            "api_tree_rss_s1": s1_rss_api,
            "worker_tree_rss_s1": s1_rss_wk,
            "api_tree_rss_s3": s3_rss_api,
            "worker_tree_rss_s3": s3_rss_wk,
        }

        # ------------------------------------------------------------------
        # STAGE 4: REACTIVATE EPOCH 5 (18001) + BENCHMARKS
        # ------------------------------------------------------------------
        t_re = time.perf_counter()
        api_proc, api_log, s4_api_s = start_api(
            18001, EPOCH5_ID, POLICY_YAML, LOG_DIR / "api_s4_epoch5_reactivate.log"
        )
        wk_proc, wk_log = start_worker(18001, LOG_DIR / "wk_s4_epoch5_reactivate.log")
        client = httpx.Client(base_url="http://127.0.0.1:18001", timeout=120.0)
        re_e5_req, re_e5_sr, _, re_e5_cold_ms, _ = run_search(
            client,
            site,
            cams,
            rb_seed["starts_at"],
            rb_seed["ends_at"],
            query_jpeg=q_jpg,
        )
        reactivate_s = round(time.perf_counter() - t_re, 2)
        assert re_e5_sr["appearance_policy"] == e5_sr["appearance_policy"]
        assert re_e5_sr["auto_link_enabled"] is False
        assert re_e5_sr["review_only"] is True
        assert ranking_sig(re_e5_sr) == ranking_sig(e5_sr)

        e5_fresh_ms = []
        e5_replay_ms = []
        for _ in range(5):
            _, _, _, fresh, replay = run_search(
                client,
                site,
                cams,
                rb_seed["starts_at"],
                rb_seed["ends_at"],
                query_jpeg=q_jpg,
            )
            e5_fresh_ms.append(fresh)
            e5_replay_ms.append(replay)
        s4_snap = vector_snapshot(engine, site)
        assert s4_snap["models"] == s2_snap["models"]
        assert s4_snap["work_counts"] == s2_snap["work_counts"]
        s4_rss_api = tree_rss_mib(api_proc.pid)
        s4_rss_wk = tree_rss_mib(wk_proc.pid)
        client.close()
        stop_proc(wk_proc, wk_log)
        wk_proc = wk_log = None
        stop_proc(api_proc, api_log)
        api_proc = api_log = None

        e5_sql_ms = bench_pg_vector_sql(engine, site, EPOCH5_ID)
        # Verify ALL recording & crop files are byte-identical to baseline!
        changed_files = [
            p
            for p, sha in rb_seed["file_digests"].items()
            if file_sha256(Path(p)) != sha
        ]
        assert changed_files == [], f"Source files changed: {changed_files}"

        report["stage4_reactivate_epoch5"] = {
            "reactivate_to_first_search_s": reactivate_s,
            "api_startup_s": round(s4_api_s, 2),
            "candidate_index_reused": True,
            "ranking_exact_match_to_stage2": True,
            "review_only": True,
            "cold_fresh_ms": re_e5_cold_ms,
            "warm_fresh_search": stats_ms(e5_fresh_ms),
            "warm_replay": stats_ms(e5_replay_ms),
            "pgvector_sql": e5_sql_ms,
            "api_tree_rss_s4": s4_rss_api,
            "worker_tree_rss_s4": s4_rss_wk,
            "source_files_unchanged": True,
        }

        # ------------------------------------------------------------------
        # STAGE 5: LIVE TEXT-ONLY & COMBINED SEARCH (RAM-GUARDED)
        # ------------------------------------------------------------------
        ram_now = free_ram_gb()
        if ram_now < 1.0:
            report["semantic_live"] = {
                "status": "BLOCKED",
                "reason": f"Free RAM {ram_now} GiB < 1.0 GiB safety floor",
            }
        else:
            api_proc, api_log, _ = start_api(
                18001, EPOCH5_ID, POLICY_YAML, LOG_DIR / "api_s5_semantic.log"
            )
            wk_proc, wk_log = start_worker(18001, LOG_DIR / "wk_s5_semantic.log")
            client = httpx.Client(base_url="http://127.0.0.1:18001", timeout=180.0)
            try:
                wp = client.post(
                    f"/v2/sites/{site}/work-plans",
                    json={
                        "camera_ids": cams,
                        "starts_at": rb_seed["starts_at"],
                        "ends_at": rb_seed["ends_at"],
                        "features": {
                            "tracking": e5_features["tracking"],
                            "appearance": e5_features["appearance"],
                            "semantic": e5_features["semantic"],
                        },
                    },
                )
                wp.raise_for_status()
                ws = client.post(
                    f"/v2/sites/{site}/work-plans/{wp.json()['id']}/submit",
                    headers={"Idempotency-Key": f"s5-sem-{secrets.token_hex(4)}"},
                )
                ws.raise_for_status()
                t_sem = time.perf_counter()
                wait_work_complete(client, site, ws.json()["id"], timeout_s=240)
                sem_idx_s = round(time.perf_counter() - t_sem, 2)

                _, txt_sr, _, txt_cold_ms, txt_warm_ms = run_search(
                    client,
                    site,
                    cams,
                    rb_seed["starts_at"],
                    rb_seed["ends_at"],
                    prompt="person wearing a blue jacket",
                )
                assert txt_sr["input_mode"] == "text"
                assert txt_sr["review_only"] is True

                _, cmb_sr, _, cmb_cold_ms, cmb_warm_ms = run_search(
                    client,
                    site,
                    cams,
                    rb_seed["starts_at"],
                    rb_seed["ends_at"],
                    prompt="person wearing a blue jacket",
                    query_jpeg=q_jpg,
                )
                assert cmb_sr["input_mode"] == "combined"
                assert cmb_sr["appearance_policy"].startswith("epoch5-conservative-v1:")
                assert cmb_sr["review_only"] is True
                assert cmb_sr["auto_link_enabled"] is False
                report["semantic_live"] = {
                    "status": "PASS",
                    "free_ram_gb_before": ram_now,
                    "semantic_index_s": sem_idx_s,
                    "text_cold_ms": txt_cold_ms,
                    "text_warm_replay_ms": txt_warm_ms,
                    "text_results": len(txt_sr["results"]),
                    "combined_cold_ms": cmb_cold_ms,
                    "combined_warm_replay_ms": cmb_warm_ms,
                    "combined_results": len(cmb_sr["results"]),
                    "combined_review_only": cmb_sr["review_only"],
                    "worker_tree_rss": tree_rss_mib(wk_proc.pid),
                }
            finally:
                client.close()
                stop_proc(wk_proc, wk_log)
                wk_proc = wk_log = None
                stop_proc(api_proc, api_log)
                api_proc = api_log = None

        # ------------------------------------------------------------------
        # PHASE 5C-3: INTERRUPTED INDEXING & LEASE RECOVERY
        # ------------------------------------------------------------------
        rec_seed = _seed_site(
            engine, "phase5c-rec", selected[:2], crop_lookup, fr_features["tracking"]
        )
        report["recovery"] = run_recovery_checks(engine, rec_seed, e5_features)

        # ------------------------------------------------------------------
        # PHASE 5C-4: MODEL FAILURE SIMULATIONS
        # ------------------------------------------------------------------
        report["failure_simulations"] = run_failure_simulations(site, e5_req_id)

        report["final_db"] = vector_snapshot(engine, site)
        report["status"] = "PASS"
        OUT_JSON.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
    finally:
        stop_proc(wk_proc, wk_log)
        stop_proc(api_proc, api_log)
        remove_junction(reg_link)


if __name__ == "__main__":
    main()
