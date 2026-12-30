"""Measure indexed search through the running R7 preview API."""

import argparse
import json
import time
import uuid

import requests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=uuid.UUID)
    parser.add_argument("prompt", nargs="+")
    parser.add_argument("--api", default="http://127.0.0.1:8004")
    parser.add_argument(
        "--review",
        action="store_true",
        help="Save a trial rejection in a fresh journey",
    )
    args = parser.parse_args()
    base = f"{args.api}/v2/sites/{args.site}"
    window = dict(
        start="2026-12-25T12:55:00", end="2026-12-25T12:57:00", timezone="Asia/Kolkata"
    )
    with requests.Session() as client:
        for prompt in args.prompt:
            start = time.monotonic()
            response = client.post(
                f"{base}/search-plans",
                json=dict(prompt=prompt, window=window),
                timeout=60,
            )
            response.raise_for_status()
            plan = response.json()
            if plan["status"] != "ready" or not plan["execution_available"]:
                print(
                    json.dumps(
                        dict(
                            prompt=prompt,
                            status=plan["status"],
                            message=plan.get("message")
                            or plan.get("interpretation", {}).get("limitations")
                            or plan.get("interpretation", {}).get("clarifications"),
                        )
                    ),
                    flush=True,
                )
                continue
            scope = plan["processing"]
            if len(scope["coverage"]) != 8 or any(
                c["covered_seconds"] != 120 for c in scope["coverage"]
            ):
                raise SystemExit(
                    "Expected eight cameras with two minutes of indexed coverage"
                )
            response = client.post(
                f"{base}/search-plans/{scope['plan_id']}/submit",
                headers={"Idempotency-Key": uuid.uuid4().hex},
                timeout=60,
            )
            response.raise_for_status()
            submitted = time.monotonic() - start
            request_id = response.json()["id"]
            url = f"{base}/search-requests/{request_id}"
            while True:
                response = client.get(f"{url}/results", timeout=90)
                response.raise_for_status()
                result = response.json()
                if result["status"] != "processing":
                    break
                if time.monotonic() - start > 120:
                    raise SystemExit("Search timed out")
                time.sleep(0.25)
            elapsed = time.monotonic() - start
            if result["status"] != "completed" or result["progress"]["complete"] != 24:
                raise SystemExit(result["progress"])
            hits = result["results"]
            report = dict(
                prompt=prompt,
                request_id=request_id,
                submission_seconds=submitted,
                result_seconds=elapsed,
                hits=len(hits),
            )
            if hits:
                media = hits[0]["media_id"]
                image = client.get(f"{url}/results/{media}/image", timeout=30)
                image.raise_for_status()
                if not image.content.startswith(bytes.fromhex("ffd8")):
                    raise SystemExit("Expected JPEG evidence")
                report["evidence_seconds"] = time.monotonic() - start
                if args.review:
                    proposal = client.post(
                        f"{url}/journey-plans",
                        json=dict(
                            media_id=media,
                            camera_ids=[c["camera_id"] for c in scope["coverage"]],
                            window=window,
                        ),
                        timeout=60,
                    )
                    proposal.raise_for_status()
                    if not proposal.json()["can_execute"]:
                        raise SystemExit("Investigation coverage unavailable")
                    path = f"{url}/journeys/{proposal.json()['id']}"
                    journey = client.post(f"{path}/evaluate", timeout=60)
                    journey.raise_for_status()
                    saved = journey.json()
                    data = saved["result"]
                    if data["candidates"]:
                        decision = dict(
                            version=saved["version"],
                            decisions={data["candidates"][0]["track_id"]: "rejected"},
                        )
                        update = client.put(f"{path}/review", json=decision, timeout=30)
                        update.raise_for_status()
                        stale = client.put(f"{path}/review", json=decision, timeout=30)
                        history = client.get(f"{url}/journeys", timeout=30)
                        history.raise_for_status()
                        replay = client.get(path, timeout=30)
                        replay.raise_for_status()
                        if (
                            stale.status_code != 409
                            or replay.json() != update.json()
                            or saved["id"] not in [row["id"] for row in history.json()]
                        ):
                            raise SystemExit("Review or history mismatch")
                        report["review_replayed"] = True
                else:
                    journey = client.post(
                        f"{url}/journey", json={"media_id": media}, timeout=60
                    )
                    journey.raise_for_status()
                    data = journey.json()
                report["candidates"] = len(data["candidates"])
                report["topology_revision"] = data["topology_revision"]
                report["other_cameras"] = len(
                    {row["camera_id"] for row in data["candidates"]}
                    - {data["reference"]["camera_id"]}
                )
            print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
