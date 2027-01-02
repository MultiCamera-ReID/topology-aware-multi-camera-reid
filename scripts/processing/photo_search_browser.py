"""R9c local regression. Use a disposable site with known footage and active workers."""

import argparse
import re
from uuid import UUID

import cv2
from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--site", required=True, type=UUID)
parser.add_argument("--url", required=True)
parser.add_argument("--clip", required=True)
parser.add_argument("--day", required=True)
parser.add_argument("--mobile", action="store_true")
args = parser.parse_args()
cap = cv2.VideoCapture(args.clip)
frame = cap.read()[1]
cap.release()
photo = dict(
    name="group.jpg",
    mimeType="image/jpeg",
    buffer=cv2.imencode(".jpg", frame)[1].tobytes(),
)
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge")
    page = browser.new_page(
        viewport={"width": 390 if args.mobile else 1440, "height": 900}
    )
    page.set_default_timeout(15000)
    expect.set_options(timeout=15000)
    submissions = []
    page.on("pageerror", lambda e: print("browser error", e))
    page.on(
        "response",
        lambda r: submissions.append(r.url) if r.url.endswith("/submit") else None,
    )
    page.goto(f"{args.url}/investigate?site={args.site}")

    def button(name):
        return page.get_by_role("button", name=name, exact=True).first

    def tab(name):
        page.get_by_role("navigation").get_by_role(
            "link", name=name, exact=True
        ).click()

    try:
        button("Review search").click()
        expect(
            page.get_by_text("Add a photo or describe the person.", exact=True)
        ).to_be_visible()
        with page.expect_file_chooser() as chooser:
            button("Share image").press("Enter")
        chooser.value.set_files(photo)
        person = button("Select person 1")
        expect(person).to_be_visible()
        person.press("Enter")
        button("Use this person").press("Enter")
        expect(page.get_by_text("Person selected", exact=True)).to_be_visible()
        button("Review search").press("Enter")
        expect(page.get_by_text(re.compile("What date or time"))).to_be_visible()
        button("Set date and time").click()
        page.get_by_label("Full day", exact=True).fill(args.day)
        # Make the tab transition occur before the proposal response is consumed.
        page.evaluate("""() => {
            const fetch = window.fetch;
            window.fetch = async (...args) => {
              const response = await fetch(...args);
              if (String(args[0]).endsWith('/search-plans')) {
                await new Promise(resolve => {window.releasePlan = resolve});
              }
              return response;
            };
            window.restoreFetch = () => {window.fetch = fetch; window.releasePlan()};
        }""")
        button("Update proposal").click()
        page.wait_for_function("typeof window.releasePlan === 'function'")
        tab("Storage")
        page.evaluate("window.restoreFetch()")
        tab("Search")
        expect(page.locator(".start-search")).to_be_enabled()
        with page.expect_file_chooser() as chooser:
            button("Change image").click()
        chooser.value.set_files(photo)
        expect(button("Select person 2")).to_be_visible()
        expect(page.locator(".start-search")).to_have_count(0)
        button("Select person 2").press("Enter")
        expect(page.get_by_text("Person selected", exact=True)).to_be_visible()
        assert page.evaluate("""async () => {
            const url = document.querySelector('.person-thumbnail image').href.baseVal;
            return (await fetch(url)).ok;
        }""")
        button("Crop").click()
        page.get_by_role("slider", name="Left").press("ArrowRight")
        button("Use crop").click()
        expect(page.get_by_text("Person selected", exact=True)).to_be_visible()
        button("Review search").press("Enter")
        with page.expect_response(
            lambda r: r.url.endswith("/results"), timeout=65000
        ) as returned:
            page.locator(".start-search").press("Enter")
        data = returned.value.json()
        assert (
            data["input_mode"] == "image" and data["results"] and len(submissions) == 1
        )
        expect(page.get_by_role("heading", name="Possible matches")).to_be_visible()
        print("Image search", page.url, len(data["results"]))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        button("Play footage").click()
        page.wait_for_function(
            "document.querySelector('dialog[open] video')?.readyState>=1"
        )
        page.keyboard.press("Escape")
        button("Lock person").click()
        button("Review indexed coverage").click()
        button("Find further sightings").click()
        button("Review next sighting").click()
        button("Accept sighting").click()
        button("Save reviewed journey").click()
        expect(page.get_by_text(re.compile("^Saved review .*expires"))).to_be_visible()
        button("Print or export journey").click()
        with page.expect_download() as download:
            button("Download PNG").click()
        assert download.value.path().stat().st_size > 100
        print("Playback, lock, review, export passed")
        request = page.url.split("request=")[1].split("&")[0]
        page.goto(f"{args.url}/history?site={args.site}")
        with page.expect_response(lambda r: r.url.endswith("/results")) as saved:
            page.locator(f'a[href*="request={request}"]').first.click()
        replay = saved.value.json()
        assert replay["saved_review"] and replay["results"] == data["results"]
        print("History replay passed")
    except Exception:
        print(page.locator("body").inner_text()[-1300:])
        raise
    finally:
        browser.close()
