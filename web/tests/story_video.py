"""Repeated visits and exact video seeking with Step 06 marker footage."""

import os
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playback import fixtures
from playwright.sync_api import expect, sync_playwright


def check(page, root):
    streams = fixtures(root)[:2]
    tracks = [
        dict(
            key=k,
            identity="group",
            camera=c,
            exclusion=None,
            start_us=start * 100000,
            end_us=(start + 5) * 100000,
        )
        for k, c, start in [("a", 0, 2), ("b", 1, 5), ("c", 0, 30)]
    ]
    visits = [
        dict(
            key=t["key"],
            camera=t["camera"],
            start=t["start_us"] / 1e6,
            end=t["end_us"] / 1e6,
            status="linked",
        )
        for t in tracks
    ]
    obs = [
        dict(
            track=t["key"],
            camera=t["camera"],
            identity="group",
            exclusion=None,
            frame=i,
            timestamp_us=us,
            width=640,
            height=360,
            detection=dict(box=[100, 50, 200, 220], confidence=0.95),
        )
        for t in tracks
        for i, us in streams[t["camera"]]["timeline"]
        if t["start_us"] <= us <= t["end_us"]
    ]
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def serve(route):
        uri = urlparse(route.request.url)
        path = uri.path
        query = parse_qs(uri.query)
        if path.endswith("/video"):
            data = (root / (path.split("/")[-2] + ".mp4")).read_bytes()
            offset = int(
                route.request.headers.get("range", "bytes=0-")[6:].split("-")[0]
            )
            return route.fulfill(
                status=206,
                body=data[offset:],
                headers={
                    "Content-Type": "video/mp4",
                    "Accept-Ranges": "bytes",
                    "Content-Range": f"bytes {offset}-{len(data) - 1}/{len(data)}",
                },
            )
        if path.endswith("/runs"):
            data = [
                dict(
                    id="fixture",
                    status="completed",
                    payload=dict(
                        mode="video",
                        sources=[dict(camera=0), dict(camera=1)],
                        start=0,
                        end=150,
                    ),
                )
            ]
        elif path.endswith("/people"):
            data = {t["key"]: dict(camera=t["camera"], number=1) for t in tracks}
        elif path.endswith("/tracks"):
            data = tracks
        elif path.endswith("/playback"):
            data = streams
        elif path.endswith("/group"):
            data = dict(
                identity="group",
                timeline=visits,
                crops=[],
                links=[
                    dict(
                        a="a",
                        b="b",
                        cosine=0.89,
                        variants=dict(combined=[0.91, "shared_visibility", "accepted"]),
                    ),
                    dict(
                        a="b",
                        b="c",
                        variants=dict(combined=[0.90, "unknown_route", "accepted"]),
                    ),
                ],
            )
        elif path.endswith("/topology"):
            data = dict(
                graph=dict(id="test", config={}, version="manual-video-v1"),
                edges=[
                    dict(
                        source=0,
                        target=1,
                        adjacent=True,
                        overlap=True,
                        seconds=[1, 2, 3],
                    )
                ],
            )
        elif path.endswith("/maps"):
            data = [
                dict(
                    id="layout",
                    plan="floor",
                    positions={"0": [0.25, 0.25], "1": [0.75, 0.75]},
                )
            ]
        elif path.endswith("/plan/floor"):
            return route.fulfill(
                content_type="image/svg+xml",
                body='<svg xmlns="http://www.w3.org/2000/svg" width="90" height="60"/>',
            )
        elif path.endswith("/window"):
            items = [o for o in obs if o["track"] == query["track"][0]]
            data = dict(
                items=items, frame=int(query.get("frame", [items[0]["frame"]])[0])
            )
        elif path.endswith("/detections"):
            data = dict(items=sorted(obs, key=lambda o: o["timestamp_us"]), more=False)
        elif path.endswith("/ranking"):
            data = dict(combined=[], appearance=[])
        elif path.endswith("/match-review"):
            data = dict(items=[], total=0, excluded=0, lookup_ms=1, ranking_ms=1)
        elif path.endswith("/semantic"):
            data = dict(total=0, done=0)
        elif path.endswith("/overlays"):
            data = [o for o in obs if o["camera"] == 0]
        else:
            data = []
        route.fulfill(json=data)

    page.route("**/v1/**", serve)
    page.goto(
        os.getenv("SCOUT_WEB_URL", "http://127.0.0.1:5173").rstrip("/")
        + "/search?run=fixture"
    )
    page.locator(".pv-card").click()
    panel = page.locator(".evidence")
    expect(panel.locator(".visits section")).to_have_count(3)
    expect(panel.locator(".visits section").filter(has_text="Camera 00")).to_have_count(
        2
    )
    panel.get_by_text("Lock person", exact=True).click()
    panel.get_by_text("All detections", exact=True).click()
    panel.locator(".detectionRow").last.click()
    page.wait_for_function(
        "document.querySelector('.storyMedia video')?.currentTime===3.5"
    )
    panel.get_by_text("Play 3 s clip").click()
    page.wait_for_function(
        "document.querySelector('.storyMedia video')?.currentTime>3.65"
    )
    panel.get_by_text("Stop clip").click()
    panel.get_by_text("Open camera").click()
    expect(page.get_by_label("Session timeline")).to_have_value("3500000")
    expect(page.locator(".box.pinned")).to_have_count(1)
    page.go_back()
    expect(panel.locator(".visits section")).to_have_count(3)
    page.goto(
        os.getenv("SCOUT_WEB_URL", "http://127.0.0.1:5173").rstrip("/")
        + "/map?run=fixture"
    )
    journey = page.locator(".personMap")
    expect(journey.locator(".visitMap button")).to_have_count(3)
    expect(journey.locator(".visitStrip button")).to_have_count(3)
    node = journey.locator(".cameraDiagram a").first
    node.focus()
    expect(journey.locator(".cameraVisits section")).to_have_count(2)
    journey.locator(".journeyEdges button").first.hover()
    expect(journey.locator(".journeyEvidence")).to_contain_text("0.910")
    journey.locator(".journeyEdges button").last.focus()
    expect(journey.locator(".journeyEvidence")).to_contain_text(
        "Missing coverage 2.000 s"
    )
    expect(journey.locator(".journeyEvidence")).to_contain_text("Uncertain transition")
    journey.locator(".visitStrip button").last.click()
    page.wait_for_function(
        "document.querySelector('.journeyClip video')?.currentTime===3"
    )
    expect(journey.locator(".visitMap [aria-pressed=true]")).to_contain_text("Return")
    journey.locator(".visitStrip button").first.click()
    journey.get_by_text("Play journey", exact=True).click()
    expect(journey.locator("aside h3")).to_contain_text("Visit 2 of 3")
    expect(journey.locator(".cameraDiagram a[aria-current=true]")).to_have_attribute(
        "aria-label", "Camera 01 · Visits 2"
    )
    expect(journey.locator("aside h3")).to_contain_text("Between visits 2 and 3")
    journey.get_by_text("Pause journey", exact=True).click()
    journey.get_by_text("Play journey", exact=True).click()
    expect(journey.locator("aside h3")).to_contain_text("Return visit")
    expect(journey.locator(".visitStrip [aria-current=true]")).to_contain_text(
        "3 · Cam 0"
    )
    expect(journey.get_by_text("Replay journey", exact=True)).to_be_visible()
    journey.get_by_label("Layout").select_option("layout")
    expect(journey.locator(".cameraDiagram image")).to_have_count(1)
    expect(journey.locator(".cameraDiagram path")).to_have_count(0)
    page.set_viewport_size({"width": 390, "height": 850})
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    journey.get_by_text("Open visit 3 in camera").click()
    expect(page.get_by_label("Session timeline")).to_have_value("3000000")
    assert not errors, errors


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        check(browser.new_page(), Path(tmp))
        browser.close()
