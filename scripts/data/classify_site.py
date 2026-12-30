"""Explicitly classify an existing archive site as standard, demo, or qa.

Never guesses classification from site names. Run against the admin-enabled API
(ARCHIVE_ALLOW_TEST_SITES=1) or directly against the configured database.
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from uuid import UUID


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default="http://127.0.0.1:8000", help="Admin-enabled backend URL")
    parser.add_argument("--site", required=True, type=UUID, help="Exact site UUID to classify")
    parser.add_argument("--kind", required=True, choices=("standard", "demo", "qa"))
    args = parser.parse_args()

    url = f"{args.api.rstrip('/')}/v2/sites/{args.site}"
    body = json.dumps({"site_kind": args.kind}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="PUT",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            row = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        print(f"Failed ({exc.code}): {detail}", file=sys.stderr)
        return 1

    print(json.dumps({
        "id": row["id"],
        "name": row["name"],
        "site_kind": row.get("site_kind"),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
