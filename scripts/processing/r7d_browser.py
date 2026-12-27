"""Run the local Sequence 1 rehearsal in Edge with Playwright installed."""

import csv
import statistics
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

site = "1c239d67-8175-4d63-a8c0-9b4db5de2f4a"


def click(p, label):
    p.get_by_role("button", name=label, exact=True).first.click()


def search(p, prompt):
    p.goto("http://127.0.0.1:5177/investigate?site=" + site)
    p.locator("select").first.locator("option:checked").filter(
        has_text="SCOUT Sequence 1 - Eight Camera Playback"
    ).wait_for(state="attached")
    p.locator("textarea").first.fill(prompt)
    click(p, "Set date and time")
    for i, t in enumerate(["12:55", "12:57"]):
        p.locator("input[type=datetime-local]").nth(i).fill("2026-12-25T" + t)
    click(p, "Plan this search")
    btn = p.locator("button").filter(has_text="Search indexed footage").first
    btn.wait_for()
    btn.scroll_into_view_if_needed()
    start = time.monotonic()
    with p.expect_response(lambda r: r.url.endswith("/results"), timeout=90000) as res:
        btn.click()
    hits = res.value.json()["results"]
    img = p.locator(".live-results img").first
    img.scroll_into_view_if_needed()
    img.evaluate(
        """async image => {
            await image.decode();
            await new Promise(resolve => requestAnimationFrame(
                () => requestAnimationFrame(resolve)
            ));
        }"""
    )
    elapsed = time.monotonic() - start
    print(prompt, round(elapsed, 3), len(hits), flush=True)
    return elapsed


def main():
    out = Path("artifacts/r7d") / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    with sync_playwright() as w, (out / "timings.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["prompt", "seconds"])
        browser = w.chromium.launch(channel="msedge")
        p = browser.new_page(viewport=dict(width=1500, height=1000))
        search(p, "a person wearing a jacket")
        samples = []
        for color in ["red", "blue", "black", "white", "green", "yellow"]:
            for garment in ["shirt", "jacket", "hoodie", "sweater", "coat"]:
                prompt = f"a person wearing a {color} {garment}"
                elapsed = search(p, prompt)
                samples.append(elapsed)
                writer.writerow([prompt, elapsed])
                stream.flush()
                p.locator(".live-results img").first.screenshot(
                    path=str(out / f"{color}-{garment}.png")
                )
        browser.close()
        print("median", statistics.median(samples), "p95", sorted(samples)[28])


if __name__ == "__main__":
    main()
