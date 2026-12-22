"""Exercise uploads through nginx using generated H.264 footage only."""

import io
import os
from uuid import uuid4

import av
import numpy as np
from playwright.sync_api import expect, sync_playwright


def recording():
    data = io.BytesIO()
    with av.open(data, "w", format="mp4") as video:
        stream = video.add_stream("libx264", rate=10)
        stream.width, stream.height = 160, 96
        stream.pix_fmt = "yuv420p"
        for i in range(10):
            frame = np.full((96, 160, 3), i * 20, np.uint8)
            video.mux(stream.encode(av.VideoFrame.from_ndarray(frame, format="rgb24")))
        video.mux(stream.encode())
    return dict(name="gate.mp4", mimeType="video/mp4", buffer=data.getvalue())


def main():
    base = os.getenv("SCOUT_WEB_URL", "http://127.0.0.1:5173/").rstrip("/")
    name = "Browser test " + str(uuid4())
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page()
        page.on("dialog", lambda d: d.accept())
        page.set_default_timeout(8000)
        page.goto(base)
        page.get_by_text("Upload videos", exact=True).click()
        page.get_by_label("Session name").fill(name)
        page.locator("input[type=file]").set_input_files([recording(), recording()])
        with page.expect_response(
            lambda r: r.request.method == "POST" and r.url.endswith("/sessions")
        ) as response:
            page.get_by_text("Upload 2 recordings").click()
        sid = response.value.json()["id"]
        path = base + "/v1/sessions/" + sid
        try:
            expect(page.locator(".recording")).to_have_count(2)
            page.wait_for_function(
                "Array.from(document.querySelectorAll('video')).filter(v=>v.videoWidth===160).length===2"
            )
            page.get_by_label("Camera name").first.fill("North")
            page.get_by_label("Offset (seconds)").first.fill("1.25")
            page.get_by_text("Save session").click()
            expect(page.locator(".actions")).to_contain_text("Revision 4")
            page.reload()
            page.set_viewport_size({"width": 390, "height": 844})
            page.get_by_label("Saved drafts").select_option(sid)
            expect(page.get_by_label("Camera name").first).to_have_value("North")
            expect(page.get_by_label("Offset (seconds)").first).to_have_value("1.25")
            page.get_by_label("Camera name").first.fill("Unsaved")
            page.get_by_label("Reload drafts").click()
            expect(page.get_by_label("Camera name").first).to_have_value("North")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            for count in (1, 0):
                page.locator(".recording button").first.click()
                expect(page.locator(".recording")).to_have_count(count)
            page.get_by_text("Delete empty draft").click()
            expect(page.locator("h1")).to_have_text("Upload camera videos")
            print("Recording session browser test passed")
        finally:
            result = page.request.get(path)
            if result.ok:
                draft = result.json()
                assert draft["name"] == name
                for cam in draft["cameras"]:
                    draft = page.request.delete(
                        path
                        + "/media/"
                        + cam["media"]["id"]
                        + "?revision="
                        + str(draft["revision"])
                    ).json()
                assert page.request.delete(
                    path + "?revision=" + str(draft["revision"])
                ).ok
            browser.close()


if __name__ == "__main__":
    main()
