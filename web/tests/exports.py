"""Chrome export checks. Use temporary downloads only. Requires pypdf, av and Pillow."""

import csv
import io
import json
import os
from pathlib import Path
from urllib.parse import urlparse

import av
from PIL import Image
from playwright.sync_api import expect, sync_playwright
from pypdf import PdfReader

root = os.getenv("SCOUT_WEB_URL", "http://127.0.0.1:15180").rstrip("/")


def open_map(page, run, identity, number):
    lock = json.dumps(dict(run=run, identity=identity, number=number))
    page.add_init_script(
        "sessionStorage.setItem('scout.personLock',JSON.stringify(" + lock + "))"
    )
    page.goto(root + "/map?run=" + run)
    page.get_by_role("button", name="Export journey").click()
    return page.get_by_role("dialog", name="Export journey")


def download(page, dialog, fmt):
    if dialog.get_by_label("Format").input_value() != fmt:
        dialog.get_by_label("Format").select_option(fmt)
    with page.expect_download(timeout=12000) as pending:
        dialog.get_by_text("Download " + fmt.upper(), exact=True).click()
    return pending.value.path()


def live(page):
    case = json.loads(Path("artifacts/ui-reference-a51913b/query.json").read_bytes())
    run = case["run"]["id"]
    journey = case["journey"]
    dlg = open_map(page, run, journey["identity"], 237)
    expect(dlg.locator("img,input[type=checkbox]")).to_have_count(0)
    expect(dlg.locator("option[value=mp4]")).to_have_count(0)
    expect(dlg).to_contain_text("Metadata only")
    page.keyboard.press("Escape")
    expect(dlg).to_have_count(0)
    page.get_by_role("button", name="Export journey").focus()
    page.keyboard.press("Enter")
    report = json.loads(download(page, dlg, "json").read_bytes())
    assert report["metadata"]["alias"] == "Person 237"
    assert report["metadata"]["graph_id"] == case["run"]["graph_id"]
    assert report["metadata"]["model_id"] == case["run"]["model_id"]
    assert "crops" not in report
    visits = report["visits"]
    assert len(visits) == 4 and visits[2]["transition"] == "uncertain"
    assert round(visits[2]["missing_coverage_s"], 3) == 12.904
    assert round(visits[2]["gap_s"], 3) == 13.612
    for i, (visit, source) in enumerate(zip(visits, journey["timeline"], strict=True)):
        assert visit["track"] == source["key"] and visit["start_s"] == source["start"]
        assert visit["confidence"] is None
        if i:
            link = next(
                (
                    pair
                    for pair in journey["links"]
                    if {pair["a"], pair["b"]}
                    == {visits[i - 1]["track"], visit["track"]}
                ),
                None,
            )
            assert visit["association_score"] == (
                link["variants"]["combined"][0] if link else None
            )
    rows = list(
        csv.DictReader(
            download(page, dlg, "csv").read_text(encoding="utf-8-sig").splitlines()
        )
    )
    assert [r["track"] for r in rows] == [v["track"] for v in visits]
    assert float(rows[1]["association_score"]) == visits[1]["association_score"]
    reader = PdfReader(download(page, dlg, "pdf"))
    assert all(not p.images for p in reader.pages)
    text = reader.pages[0].extract_text()
    assert "Person 237" in text and "12.904" in text and "UNCERTAIN" in text
    png = Image.open(download(page, dlg, "png"))
    assert png.format == "PNG" and png.width >= 1000
    print("SCOUT metadata and four formats passed")


def single(page):
    page.on("pageerror", lambda e: print(e))
    image = io.BytesIO()
    Image.new("RGB", (90, 160), "green").save(image, format="PNG")

    def serve(route):
        path = urlparse(route.request.url).path
        if path.endswith("/runs"):
            data = [
                dict(
                    id="fixture",
                    status="completed",
                    model_id="model",
                    graph_id="graph",
                    payload=dict(
                        mode="video", sources=[dict(camera=0)], start=0, end=10
                    ),
                )
            ]
        elif path.endswith("/playback"):
            data = [dict(camera=0, name="=1+1")]
        elif path.endswith("/topology"):
            data = dict(graph=dict(id="graph", version="estimated-video-v1"), edges=[])
        elif path.endswith("/person"):
            data = dict(
                identity="person",
                timeline=[
                    dict(
                        key="only",
                        camera=0,
                        start=None,
                        end=None,
                        status="missing_time",
                    )
                ],
                links=[],
                crops=[dict(key="only", frame=0)],
            )
        elif "/crops/" in path:
            return route.fulfill(body=image.getvalue(), content_type="image/png")
        elif path.endswith("/window"):
            data = dict(items=[])
        else:
            data = []
        route.fulfill(json=data)

    page.route("**/v1/**", serve)
    downloads = []
    page.on("download", lambda d: downloads.append(d))
    dlg = open_map(page, "fixture", "person", 1)
    expect(dlg).to_contain_text("unknown - unknown")
    assert dlg.evaluate("e=>e.scrollWidth<=e.clientWidth")
    dlg.get_by_label("Person alias").fill("=SUM(3,4)")
    rows = list(
        csv.DictReader(
            download(page, dlg, "csv").read_text(encoding="utf-8-sig").splitlines()
        )
    )
    assert (
        len(rows) == 1
        and rows[0]["start_s"] == ""
        and rows[0]["alias"].startswith("'=")
    )
    assert rows[0]["camera_name"] == "'=1+1"
    data = json.loads(download(page, dlg, "json").read_bytes())
    assert data["visits"][0]["start_s"] is None
    dlg.get_by_label("Format").select_option("pdf")
    dlg.get_by_role("checkbox").check()
    expect(dlg.locator("img")).to_be_visible()
    assert len(PdfReader(download(page, dlg, "pdf")).pages[0].images) == 1
    if dlg.locator("option[value=mp4]").count():
        dlg.get_by_label("Format").select_option("mp4")
        expect(dlg.get_by_text("Download MP4")).to_be_disabled()
        dlg.get_by_role("checkbox").check()
        try:
            path = download(page, dlg, "mp4")
        except Exception:
            print(dlg.locator("[role=status]").inner_text())
            raise
        with av.open(str(path)) as video:
            frames = list(video.decode(video=0))
            assert (
                frames[0].width == 1280
                and len(frames) == 9
                and abs(frames[-1].time - 1.6) < 0.01
            )
        print("MP4 verified")
        before = len(downloads)
        dlg.evaluate("""dialog => {
          const buttons = Array.from(dialog.querySelectorAll('button'));
          for (const label of ['Download MP4','Cancel'])
            buttons.find(b => b.textContent.trim() === label).click();
        }""")
        page.wait_for_timeout(2100)
        assert len(downloads) == before
    print("Single camera, missing times, CSV protection and media preview passed")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        live(browser.new_page())
        single(browser.new_page(viewport={"width": 390, "height": 850}, has_touch=True))
        browser.close()
