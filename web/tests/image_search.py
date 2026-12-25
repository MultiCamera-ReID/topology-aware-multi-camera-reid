"""Run after npm run build. Synthetic inputs and intercepted requests only."""

from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

dist = Path(__file__).resolve().parents[1] / "dist"


def check(page):
    tracks = [
        dict(
            key=k,
            camera=i % 2,
            start_us=i * 1000000,
            end_us=(i + 1) * 1000000,
            identity="one" if i < 2 else "two",
            exclusion=None,
        )
        for i, k in enumerate("abc")
    ]
    boxes = [[0, 0, 40, 100], [50, 0, 100, 100]]
    scores = dict(a=0.82, b=0.97, c=0.31)
    descriptions = []

    def respond(route):
        path = urlparse(route.request.url).path
        if path == "/search":
            return route.fulfill(path=dist / "index.html")
        if path.startswith("/assets/"):
            return route.fulfill(path=dist / path[1:])
        if path == "/v1/runs":
            return route.fulfill(
                json=[
                    dict(
                        id="test",
                        status="completed",
                        payload=dict(
                            mode="video", sources=[dict(camera=i) for i in range(2)]
                        ),
                    )
                ]
            )
        if path.endswith("/people"):
            return route.fulfill(
                json={
                    t["key"]: dict(
                        number=1 if t["identity"] == "one" else 2, camera=t["camera"]
                    )
                    for t in tracks
                }
            )
        if path.endswith("/tracks"):
            return route.fulfill(json=tracks)
        if path.endswith("/detect"):
            return route.fulfill(json=boxes)
        if path.endswith("/semantic"):
            return route.fulfill(json=dict(done=3, total=3, error=None))
        if path.endswith("/semantic/search"):
            descriptions.append(route.request.post_data_json)
            return route.fulfill(
                json=dict(
                    threshold=0.27,
                    matches={
                        k: dict(
                            score=v,
                            frame=1,
                            text=v,
                            route=k == "b" and len(descriptions) > 1,
                            accepted=k != "c",
                        )
                        for k, v in dict(a=0.31, b=0.32, c=0.21).items()
                    },
                )
            )
        if path.endswith("/search"):
            blob = route.request.post_data_buffer
            assert int.from_bytes(blob[16:20], "big") == 50
            return route.fulfill(json=scores)
        return route.fulfill(json=dict(crops=[]))

    page.route("**/*", respond)
    page.goto("http://localhost/search")
    cards = page.locator(".pv-card")
    expect(cards).to_have_count(2)
    description = page.get_by_label("Appearance", exact=True)
    description.fill("person with a red jacket")
    page.get_by_text("Search description", exact=True).click()
    expect(cards).to_have_count(1)
    expect(cards).to_contain_text("Text cosine 0.320")
    assert descriptions == [{"description": "person with a red jacket"}]
    page.evaluate("""async () => {
        const canvas=document.createElement('canvas');
        canvas.width=canvas.height=100;
        const dt=new DataTransfer();
        dt.items.add(new File([await new Promise(r=>canvas.toBlob(r))],
          "query.png",{type:"image/png"}));
        window.dispatchEvent(new ClipboardEvent("paste",{clipboardData:dt}));
    }""")
    page.get_by_text("Box 2").click()
    page.get_by_text("Search crop").click()
    expect(cards).to_have_count(1)
    expect(cards).to_contain_text("2 sightings")
    expect(cards).to_contain_text("0.970")
    expect(page.locator("canvas")).to_have_count(0)
    page.get_by_label("Use a known sighting").check()
    page.get_by_label("Anchor time (seconds)").fill("1")
    page.get_by_text("Search image and text", exact=True).click()
    expect(cards).to_contain_text("Combined score")
    expect(cards).to_contain_text("Route timing supported")
    assert descriptions[-1]["image"] == scores
    assert descriptions[-1]["anchor"] == dict(camera=0, seconds=1)
    page.get_by_text("Clear description", exact=True).click()
    expect(cards).to_contain_text("Best cosine 0.970")
    page.get_by_label("From (seconds)").fill("1.5")
    expect(cards).to_contain_text("1 sighting")
    page.get_by_label("From (seconds)").fill("2.5")
    expect(cards).to_have_count(0)
    expect(page.get_by_text("No confident match.")).to_be_visible()
    page.get_by_label("Show lower-ranked").check()
    expect(cards).to_contain_text("Person 2")
    page.set_viewport_size(dict(width=390, height=850))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    boxes.clear()
    page.evaluate("""async () => {
        const canvas=document.createElement('canvas');
        canvas.width=canvas.height=100;
        const dt=new DataTransfer();
        dt.items.add(new File([await new Promise(r=>canvas.toBlob(r))],
          "query.png",{type:"image/png"}));
        document.querySelector("main").dispatchEvent(
          new DragEvent("drop",{dataTransfer:dt,bubbles:true,cancelable:true}));
    }""")
    expect(page.get_by_text("No people detected.", exact=False)).to_be_visible()
    submit = page.get_by_text("Search crop")
    expect(submit).to_be_disabled()
    canvas = page.locator("canvas")
    rect = canvas.bounding_box()
    page.mouse.move(rect["x"] + 10, rect["y"] + 10)
    page.mouse.down()
    page.mouse.move(rect["x"] + 80, rect["y"] + 90)
    page.mouse.up()
    expect(submit).to_be_enabled()
    page.get_by_text("Clear image search").click()
    expect(canvas).to_have_count(0)


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        check(browser.new_page())
        browser.close()
