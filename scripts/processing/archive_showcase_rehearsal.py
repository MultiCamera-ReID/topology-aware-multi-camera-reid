"""Rehearse the local R7 showcase and preserve the browser evidence."""

import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from scripts.processing.indexed_archive_browser import click, search, site, sync_playwright

WEB = "http://127.0.0.1:5177"


def main():
    started = datetime.now(UTC)
    folder = Path("artifacts/r7e") / started.strftime("%Y%m%dT%H%M%SZ")
    folder.mkdir(parents=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1500, "height": 1000})
        page.set_default_timeout(20000)
        seconds = search(page, "a person wearing a red shirt")
        request_url = page.url
        click(page, "Lock person")
        click(page, "Review indexed coverage")
        with page.expect_response(
            lambda response: response.url.endswith("/evaluate")
        ) as evaluation:
            click(page, "Find further sightings")
        evaluated = evaluation.value.json()
        result = evaluated["result"]
        page.get_by_role("button", name=re.compile("^Possible sightings")).click()
        click(page, "Accept sighting")
        page.get_by_role("button", name=re.compile("^Possible sightings")).click()
        click(page, "Reject sighting")
        with page.expect_response(
            lambda response: (
                response.url.endswith("/review") and response.request.method == "PUT"
            )
        ) as review:
            click(page, "Save reviewed journey")
        saved = review.value.json()
        assert sorted(saved["decisions"].values()) == ["accepted", "rejected"]
        page.get_by_role("button", name=re.compile("^Reviewed route")).click()
        timeline = page.locator(".journey-timeline").inner_text()
        click(page, "Print or export journey")
        for extension in ("PNG", "PDF"):
            with page.expect_download() as download:
                click(page, "Download " + extension)
            download.value.save_as(folder / ("journey." + extension.lower()))
        page.goto(f"{WEB}/history?site={site}")
        request_id = parse_qs(urlsplit(request_url).query)["request"][0]
        page.locator(f'a[href$="&request={request_id}"]').click()
        page.get_by_role("button", name="Back to results", exact=True).click()
        with page.expect_response(
            lambda response: response.url.endswith("/journeys/" + saved["id"])
        ) as reopened:
            page.get_by_role("button", name=re.compile("^Open journey")).first.click()
        assert reopened.value.json()["decisions"] == saved["decisions"]
        assert page.locator(".journey-timeline").inner_text() == timeline
        (folder / "rehearsal.json").write_text(
            json.dumps(
                {
                    "started_at": started.isoformat(),
                    "repository_head": subprocess.check_output(
                        ["git", "rev-parse", "HEAD"], text=True
                    ).strip(),
                    "request_url": request_url,
                    "journey_id": saved["id"],
                    "first_evidence_seconds": seconds,
                    "map_revision": result["topology_revision"],
                    "appearance_model": result["appearance_model"],
                    "coverage": result["coverage"],
                    "review_decisions": saved["decisions"],
                    "history_reopened": True,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        print(folder)
        browser.close()


if __name__ == "__main__":
    main()
