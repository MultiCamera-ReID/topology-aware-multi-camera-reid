"""Preview a bounded R7c interval and submit its reviewed schedule."""

import argparse
import json
from datetime import datetime, timedelta
from uuid import UUID

import requests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=UUID)
    parser.add_argument("start", type=datetime.fromisoformat)
    parser.add_argument("cameras", nargs="*", type=UUID)
    parser.add_argument(
        "--archive-day",
        action="store_true",
        help="Select all cameras with recordings on this local date",
    )
    parser.add_argument("--api", default="http://127.0.0.1:8004")
    parser.add_argument("--timezone", default="Asia/Kolkata")
    parser.add_argument("--review-key")
    args = parser.parse_args()
    if args.start.tzinfo:
        parser.error("Use site local time without an offset")
    url = f"{args.api.rstrip('/')}/v2/sites/{args.site}/indexing-schedules"
    if bool(args.cameras) == args.archive_day:
        parser.error("Supply camera IDs or --archive-day")
    cameras = list(map(str, args.cameras))
    if args.archive_day:
        archive = requests.get(
            f"{args.api.rstrip('/')}/v2/sites/{args.site}/archive",
            params={"day": args.start.date().isoformat()},
            timeout=60,
        )
        archive.raise_for_status()
        cameras = sorted({row["camera"] for row in archive.json()["recordings"]})
        if not cameras:
            raise SystemExit("No registered recordings on this date")
    body = dict(
        camera_ids=cameras,
        start=args.start.isoformat(),
        end=(args.start + timedelta(minutes=2)).isoformat(),
        timezone=args.timezone,
    )
    response = requests.post(url + "/preview", json=body, timeout=60)
    response.raise_for_status()
    review = response.json()
    print(json.dumps(dict(interval=body, review=review), indent=2))
    if args.review_key:
        if not review["can_start"] or args.review_key != review["review_key"]:
            raise SystemExit("Scope changed or unavailable. Review the new preview.")
        response = requests.post(
            url + "/batch", json=dict(body, review_key=args.review_key), timeout=60
        )
        response.raise_for_status()
        print(json.dumps(response.json(), indent=2))


if __name__ == "__main__":
    main()
