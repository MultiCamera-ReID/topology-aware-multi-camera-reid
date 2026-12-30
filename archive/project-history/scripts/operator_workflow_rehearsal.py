"""Run against the disposable R8g site with its text worker active.

Creates trial search history and a simulated registry. Temporarily changes
camera pauses and map use on the isolated site. Run with other writers idle.
"""

import json
import subprocess
from pathlib import Path
from time import perf_counter
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

ROOT = "http://127.0.0.1:8052/v2/sites"
WINDOW = {
    "start": "2026-12-25T12:46:04",
    "end": "2026-12-25T12:46:16",
    "timezone": "Asia/Kolkata",
}
QUERY = {"prompt": "a person wearing a red shirt", "window": WINDOW}


def call(url, body=None, method=None, key=None):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Idempotency-Key"] = key
    request = Request(
        url,
        None if body is None else json.dumps(body).encode(),
        headers=headers,
        method=method,
    )
    with urlopen(request, timeout=90) as response:
        return json.loads(response.read() or b"null")


def work(site):
    sql = f"""SELECT id, attempt FROM archive_feature_work
              WHERE site_id='{UUID(site)}' ORDER BY id"""
    return subprocess.check_output(
        [
            "docker",
            "exec",
            "personreid-legacy-indexing-postgres-1",
            "psql",
            "-U",
            "reid_user",
            "-d",
            "r8c_testing",
            "-Atc",
            sql,
        ],
        text=True,
    ).splitlines()


def simulated_registry():
    name = "R8h simulated 22 channels"
    site = next((s for s in call(ROOT) if s["name"] == name), None)
    if site is None:
        site = call(ROOT, {"name": name, "timezone": WINDOW["timezone"]})
    api = ROOT + "/" + site["id"]
    cameras = {row["name"]: row["id"] for row in call(api)["cameras"]}
    names = {f"Simulated {i}" for i in [0, 2, *range(5, 25)]}
    for label in sorted(names - cameras.keys()):
        cameras[label] = call(api + "/cameras", {"name": label})["id"]
    assert cameras.keys() == names
    plan = call(api + "/search-plans", QUERY)
    included = plan["interpretation"]["camera_scope"]["included_camera_ids"]
    assert sorted(included) == sorted(cameras.values())
    print("All 22 simulated IDs included by the real planner", site["id"])


def rehearse(fixture):
    site = fixture["site"]
    api = ROOT + "/" + site
    camera = fixture["camera"]
    schedules = api + "/indexing-schedules"
    preference = api + "/topology/search"
    plans = api + "/search-plans"
    revision = fixture["initial"]["topology_revision"]
    original = call(preference)
    assert original["revision"] is None and revision
    before = work(site)
    assert before

    def coverage():
        return {
            r["camera_id"]: (r["paused"], r["searchable_seconds"])
            for r in call(schedules + "/coverage")["cameras"]
        }

    def pause(value):
        call(
            schedules + "/pause-cameras",
            {"camera_ids": [camera], "paused": value},
            "PUT",
        )

    def set_map(value, version):
        return call(preference, {"revision": value, "expected_version": version}, "PUT")

    def submit(plan, key):
        return call(
            plans + "/" + plan["processing"]["plan_id"] + "/submit", {}, key=key
        )

    def search(expected):
        plan = call(plans, QUERY)
        assert plan["interpretation"]["topology_revision"] == expected
        counts = plan["processing"]["work_counts"]
        assert counts["cached"] and not counts["shared"] and not counts["to_queue"]
        key = str(uuid4())
        start = perf_counter()
        request = submit(plan, key)
        assert request["indexed_only"]
        result = call(api + "/search-requests/" + request["id"] + "/results")
        elapsed = perf_counter() - start
        assert (
            result["results"] and result["association"]["topology_revision"] == expected
        )
        assert submit(plan, key)["id"] == request["id"]
        print(f"Map {expected}, submit to results API {elapsed:.3f}s, {request['id']}")

    initial = coverage()
    assert not initial[camera][0] and initial[camera][1] > 0
    try:
        pause(True)
        assert coverage() == {**initial, camera: (True, initial[camera][1])}
        search(0)
    finally:
        pause(False)
    assert coverage() == initial
    enabled = set_map(revision, original["version"])
    try:
        search(revision)
        stale = call(plans, QUERY)
    finally:
        set_map(None, enabled["version"])
    try:
        submit(stale, str(uuid4()))
    except HTTPError as error:
        assert error.code == 409 and b"changed" in error.read()
    else:
        raise AssertionError("A stale map plan was accepted")
    assert call(preference)["revision"] is None
    assert work(site) == before
    print(f"Pause, resume, stale map rejection and {len(before)} unchanged jobs passed")


if __name__ == "__main__":
    simulated_registry()
    path = Path("artifacts/r8c-isolated/r8g-data.json")
    rehearse(json.loads(path.read_text(encoding="utf-8-sig")))
