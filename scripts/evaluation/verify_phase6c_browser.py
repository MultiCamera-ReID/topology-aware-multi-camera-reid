"""Playwright acceptance test for an isolated Phase 6C Epoch 5 search."""

import argparse
import json
import os
import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def run(root):
    base = "http://127.0.0.1:18662"
    fixture = json.loads((root / "fixture.json").read_bytes())
    site = fixture["site"]
    req = fixture["request"]
    ref = fixture["reference"]
    api = f"{base}/v2/sites/{site}"
    search = f"{api}/search-requests/{req}"
    errors = []
    playback = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("PHASE6C_CHROMIUM"))
        page = browser.new_page(viewport={"width": 1480, "height": 960})
        page.set_default_timeout(45000)
        page.on("pageerror", lambda e: errors.append(str(e)))

        def check_response(response):
            if response.status >= 400:
                errors.append(f"HTTP {response.status} {response.url.split('?')[0]}")
            if (
                "/playback" in response.url
                and response.request.method == "GET"
                and response.ok
            ):
                playback.append(response.status)

        page.on("response", check_response)

        def button(name):
            return page.get_by_role("button", name=name, exact=True)

        def body(response):
            assert response.ok, response.status
            return response.json()

        try:
            results = body(page.request.get(search + "/results"))
            assert results["review_only"] and not results["auto_link_enabled"]
            assoc = results["association"]
            assert assoc["policy_identity"].startswith("epoch5-conservative-v1:")
            assert assoc["topology_revision"] == 1 and assoc["topology_configured"]
            assert assoc["appearance_links"] == assoc["topology_links"] == 0
            assert ref["media_id"] == results["results"][0]["media_id"]
            page.goto(f"{base}/investigate?site={site}&request={req}")
            page.locator(f'[id$="-hit-{ref["media_id"]}"]').get_by_role(
                "button", name="Lock person", exact=True
            ).click()
            button("Review indexed coverage").click()
            with page.expect_response(
                lambda r: r.url.endswith("/evaluate")
            ) as evaluated:
                button("Find further sightings").click()
            data = body(evaluated.value)
            result = data["result"]
            assert result["review_only"] and not result["auto_link_enabled"]
            assert result["policy_identity"] == assoc["policy_identity"]
            assert not data["decisions"]
            candidates = result["candidates"]
            first = next(
                c
                for c in candidates
                if c["camera_id"] != result["reference"]["camera_id"]
            )
            second = next(c for c in candidates if c["track_id"] != first["track_id"])
            a, b = first["track_id"], second["track_id"]

            def select(track):
                page.get_by_role(
                    "button", name=re.compile("^Possible sightings")
                ).click()
                panel = page.get_by_role("region", name="Journey timeline")
                panel.locator(f'button[data-visit="{track}"]').click()
                expect(
                    page.get_by_role("region", name="Selected footage")
                ).to_have_attribute("data-visit", track)

            def play(visit):
                video = page.get_by_role("region", name="Selected footage").locator(
                    "video"
                )
                expect(video).to_have_attribute("src", re.compile(visit["revision_id"]))
                video.evaluate("(v) => v.play()")
                page.wait_for_function(
                    "document.querySelector('.journey-view-footage video')?"
                    ".currentTime > 0.1",
                    timeout=45000,
                )
                video.evaluate("(v) => v.pause()")

            play(result["reference"])
            select(a)
            play(first)
            button("Accept sighting").click()
            select(b)
            button("Reject sighting").click()
            button("Undo decision").click()
            expect(button("Reject sighting")).to_have_attribute("aria-pressed", "false")
            button("Reject sighting").click()
            with page.expect_response(
                lambda r: r.url.endswith("/review") and r.request.method == "PUT"
            ) as saved:
                button("Save reviewed journey").click()
            record = body(saved.value)
            assert record["decisions"] == {a: "accepted", b: "rejected"}
            expect(
                page.get_by_text(re.compile("^Saved review . expires"))
            ).to_be_visible()
            page.screenshot(path=root / "saved.png")
            page.evaluate(
                "(key)=>sessionStorage.removeItem(key)",
                f"personreid-locked:{site}:{req}",
            )
            page.goto(f"{base}/history?site={site}")
            page.locator(f'a[href$="&request={req}"]').click()
            with page.expect_response(
                lambda r: r.url.endswith("/journeys/" + record["id"])
            ) as opened:
                page.get_by_role(
                    "button", name=re.compile("^Open journey")
                ).first.click()
            assert body(opened.value)["decisions"] == record["decisions"]
            expect(button("Undo decision")).to_be_visible()
            assert playback, "Expected successful playback response"
            assert not errors, errors
            report = dict(
                hits=len(results["results"]),
                candidates=len(candidates),
                policy=result["policy_identity"],
                accepted=1,
                rejected=1,
                undo=True,
                reopened=True,
                version=record["version"],
                playback=len(playback),
                browser=browser.version,
                errors=errors,
            )
            (root / "browser.json").write_text(json.dumps(report, indent=2))
            print(report)
        except Exception:
            page.screenshot(path=root / "debug.png")
            print(ascii(page.locator("body").inner_text()[-550:]), errors)
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    run(parser.parse_args().root)
