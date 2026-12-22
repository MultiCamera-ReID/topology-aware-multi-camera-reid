"""Eight synthetic video clocks. Measure playback locally without importing footage."""

import json
import os
import tempfile
from pathlib import Path

import numpy as np
from app.core.contracts import Frame
from playwright.sync_api import expect, sync_playwright
from scripts.processing.playback import encode


def fixtures(root):
    streams = []
    for c in range(8):
        period = 50000 if c % 2 else 100000
        clock = list(range(c * 50000, 6500000 - c * 100000, period))
        if c == 7:
            clock = [t for t in clock if t < 3000000 or t >= 3500000]
        # Luminance encodes session time in tenths of a second.
        frames = (
            Frame(c, i, t, np.full((360, 640, 3), 20 + 3 * (t // 100000), np.uint8))
            for i, t in enumerate(clock)
        )
        data = encode(root / f"{c}.mp4", frames, clock, period)
        streams.append(dict(camera=c, name=f"Camera {c:02d}", **data))
    return streams


def run(page, root, streams):
    url = os.getenv("SCOUT_WEB_URL", "http://127.0.0.1:5173/")
    job = dict(
        id="fixture",
        status="completed",
        payload=dict(
            mode="scout", sources=[dict(camera=c) for c in range(8)], start=0, end=150
        ),
    )
    page.route("**/v1/runs?*", lambda r: r.fulfill(json=[job]))
    page.route("**/fixture/playback", lambda r: r.fulfill(json=streams))
    page.route("**/fixture/people", lambda r: r.fulfill(json={}))
    page.route("**/overlays?*", lambda r: r.fulfill(json=[]))

    def video(route):
        c = int(route.request.url.split("/")[-2])
        data = (root / f"{c}.mp4").read_bytes()
        start = int(route.request.headers.get("range", "bytes=0-")[6:].split("-")[0])
        route.fulfill(
            status=206,
            body=data[start:],
            headers={
                "Content-Type": "video/mp4",
                "Accept-Ranges": "bytes",
                "Content-Range": f"bytes {start}-{len(data)-1}/{len(data)}",
            },
        )

    page.route("**/fixture/playback/*/video", video)
    page.goto(url)
    page.set_default_timeout(12000)

    def button(label):
        page.get_by_role("button", name=label, exact=True).click()

    def seek(us):
        page.get_by_label("Session timeline").fill(str(us))
        page.wait_for_function(
            """() => [...document.querySelectorAll('video')]
                .every(v=>!v.seeking&&v.readyState>=2)"""
        )
        page.wait_for_timeout(150)

    def markers():
        stats = page.evaluate(
            """() => {
          const t=+document.querySelector('input[type=range]').value/1e6;
          const ctx=document.createElement('canvas').getContext('2d');
          return [...document.querySelectorAll('video')].map((v,c)=>{
            ctx.drawImage(v,0,0,1,1);
            const pixel=ctx.getImageData(0,0,1,1).data[0]
            return {drift:Math.abs(v.currentTime+c*.05-t),pixel,t}
          })
        }"""
        )
        assert len(stats) == 8
        for i, v in enumerate(stats):
            assert v["drift"] <= (0.05 if i % 2 else 0.1) + 0.001, v
            assert abs(v["pixel"] - (20 + 3 * int(v["t"] * 10))) <= 5, v
        return max(v["drift"] for v in stats)

    expect(page.locator("video")).to_have_count(8)
    seek(1200000)
    drift = markers()
    button("Next frame")
    expect(page.get_by_label("Session timeline")).to_have_value("1300000")
    button("Previous frame")
    seek(3200000)
    expect(page.get_by_text("Recording gap")).to_be_visible()
    seek(6100000)
    assert page.get_by_text("Recording ended").count() > 0
    button("Rewind 10 seconds")
    expect(page.get_by_text("Not started").first).to_be_visible()
    button("2 camera layout")
    expect(page.locator("video")).to_have_count(2)
    button("Expand Camera 00")
    expect(page.locator("video")).to_have_count(1)
    button("Back to grid")
    button("8 camera layout")
    button("Full screen")
    page.wait_for_function("() => !!document.fullscreenElement")
    button("Full screen")
    page.get_by_label("Playback speed").select_option("0.5")
    seek(900000)
    button("Play")
    page.wait_for_function(
        """() => [...document.querySelectorAll('video')]
        .every(v=>v.playbackRate===0.5&&!v.paused)"""
    )
    page.get_by_label("Playback speed").select_option("1")
    moving = page.evaluate(
        """async () => {
        let peak=0
        for(let i=0;i<20;i++){
            await new Promise(r=>setTimeout(r,60))
            const times=[...document.querySelectorAll('video')]
                .map((v,c)=>v.currentTime+c*.05)
            peak=Math.max(peak,Math.max(...times)-Math.min(...times))
        }
        return peak*1000
    }"""
    )
    button("Pause")
    page.wait_for_timeout(350)
    drift = max(drift, markers())
    print(
        json.dumps(
            page.evaluate(
                """([drift,moving])=>({
      peakPlayingSpreadMs:moving,
      peakPausedDriftMs: drift*1000,
      jsHeapMiB: performance.memory?.usedJSHeapSize/1048576,
      dropped:[...document.querySelectorAll('video')]
        .reduce((n,v)=>n+v.getVideoPlaybackQuality().droppedVideoFrames,0),
      total:[...document.querySelectorAll('video')]
        .reduce((n,v)=>n+v.getVideoPlaybackQuality().totalVideoFrames,0)
    })""",
                [drift, moving],
            )
        )
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        streams = fixtures(Path(tmp))
        browser = pw.chromium.launch(channel="chrome")
        run(browser.new_page(viewport=dict(width=1440, height=950)), Path(tmp), streams)
        browser.close()
