"""Verify archive navigation against a running preview without writing site data."""

import argparse
import re

from playwright.sync_api import expect, sync_playwright


def hold_request(page, ending):
    page.evaluate(
        """ending => {
            const original = window.fetch;
            window.r8aCalls = 0;
            window.fetch = (url, options) => {
                if (options?.method !== "POST" || !String(url).endsWith(ending))
                    return original(url, options);
                window.r8aCalls += 1;
                return new Promise(resolve => {
                    window.finishR8aRequest = () => {
                        window.fetch = original;
                        resolve(new Response(JSON.stringify({detail: "R8a simulated failure"}), {
                            status: 503, headers: {"Content-Type": "application/json"}
                        }));
                    };
                });
            };
        }""",
        ending,
    )


def check_workspace(page, url, site):
    page.goto(f"{url.rstrip('/')}/?site={site}")
    navigation = page.get_by_role("navigation")

    def tab(name):
        menu = page.get_by_role("button", name="Navigation menu")
        expect(navigation.or_(menu).first).to_be_visible()
        if menu.is_visible() and menu.get_attribute("aria-expanded") != "true":
            menu.click()
        navigation.get_by_role("link", name=name, exact=True).click()

    tab("Search")
    prompt = page.get_by_role("textbox", name="What are you looking for?")
    draft = "R8a jacket search draft"
    prompt.fill(draft)
    page.get_by_role("button", name="Set date and time", exact=True).click()
    start = page.get_by_label("Start", exact=True)
    end = page.get_by_label("End", exact=True)
    start.fill("2026-12-25T12:55:00")
    end.fill("2026-12-25T12:57:00")
    prompt.focus()
    tab("History")
    expect(prompt).to_have_count(0)
    page.go_back()
    expect(prompt).to_have_value(draft)
    expect(prompt).to_be_focused()
    expect(start).to_have_value("2026-12-25T12:55")
    expect(end).to_have_value("2026-12-25T12:57")
    page.go_forward()
    tab("Search")
    expect(prompt).to_have_value(draft)

    tab("History")
    saved_search = page.locator('a[href*="&request="]:visible').first
    saved_search.click()
    expect(page.get_by_text("Archive search", exact=True).filter(visible=True).first).to_be_visible()
    tab("Storage")
    page.go_back()
    expect(page.get_by_text("Archive search", exact=True).filter(visible=True).first).to_be_visible()
    tab("Search")
    expect(prompt).to_have_value(draft)

    tab("Storage")
    page.get_by_text("How long to keep search data", exact=True).click()
    budget = page.get_by_role("spinbutton", name="Index budget in MiB")
    budget.fill("8999")
    page.get_by_role("link", name="Background indexing").click()
    add_folder = page.get_by_role("button", name="Add folder", exact=True)
    paste = page.get_by_role("button", name="Paste path", exact=True)
    expect(add_folder.or_(paste).first).to_be_visible()
    if add_folder.is_visible():
        add_folder.click()
    paste.click()
    root = page.get_by_label("Folder path on the PersonReId server")
    root.fill("/r8a-unsaved")
    tab("Storage")
    expect(budget).to_have_value("8999")
    expect(page.get_by_text("Unsaved retention settings")).to_be_visible()
    tab("Setup")
    expect(root).to_have_value("/r8a-unsaved")

    hold_request(page, "/archive-setup/scan")
    page.get_by_role("button", name="Scan folder", exact=True).click()
    page.wait_for_function("window.r8aCalls === 1")
    tab("Coverage")
    tab("Setup")
    assert page.evaluate("window.r8aCalls") == 1
    page.evaluate("window.finishR8aRequest()")
    expect(page.get_by_text("R8a simulated failure", exact=False).filter(visible=True)).to_be_visible()

    tab("Camera map")
    page.get_by_role("button", name="Suggest once", exact=True).click()
    tab("Coverage")
    tab("Camera map")
    expect(page.get_by_text("Camera coverage to compare")).to_be_visible()

    tab("Cameras")
    wall = page.get_by_role("region", name="Synchronized playback")
    expect(wall).to_be_visible()
    page.locator("video").first.scroll_into_view_if_needed()
    page.wait_for_function(
        "Array.from(document.querySelectorAll('video')).some(video => !video.paused)"
    )
    tab("History")
    page.wait_for_function(
        "Array.from(document.querySelectorAll('video')).every(video => video.paused)"
    )
    tab("Cameras")
    page.locator("video").first.scroll_into_view_if_needed()
    page.wait_for_function(
        "Array.from(document.querySelectorAll('video')).some(video => !video.paused)"
    )
    tab("Search")
    expect(prompt).to_have_value(draft)
    hold_request(page, "/search-plans")
    page.get_by_role("button", name="Review search", exact=True).click()
    page.wait_for_function("window.r8aCalls === 1")
    tab("History")
    tab("Search")
    assert page.evaluate("window.r8aCalls") == 1
    page.evaluate("window.finishR8aRequest()")
    expect(prompt).to_have_value(draft)

    cache_path = f"/v2/sites/{site}/cache"
    data = page.request.get(url.rstrip("/") + cache_path).json()
    data["policy"]["max_age_days"] += 1
    page.route("**" + cache_path, lambda route: route.fulfill(json=data))
    tab("Storage")
    expect(page.get_by_text("Retention settings changed elsewhere.", exact=False)).to_be_visible()
    expect(budget).to_have_value("8999")
    expect(page.get_by_role("button", name="Save retention settings")).to_be_disabled()
    page.get_by_role("button", name="Reset retention form").click()
    expect(budget).not_to_have_value("8999")

    picker = page.get_by_role("button", name="Active site:")
    if picker.count():
        picker.click()
        query = page.get_by_role("combobox", name="Find site")
        query.fill("no-matching-site-901829")
        expect(page.get_by_text("No sites found", exact=True)).to_be_visible()
        expect(page.locator("#site-options").get_by_role("option")).to_have_count(0)
        query.fill("")
        alternative = page.locator('#site-options [aria-selected="false"]').first
        target = alternative.get_attribute("id").removeprefix("site-option-")
        page.once("dialog", lambda dialog: dialog.dismiss())
        alternative.click()
        expect(page).to_have_url(re.compile("site=" + site))
        tab("Search")
        expect(prompt).to_have_value(draft)
        picker.click()
        page.once("dialog", lambda dialog: dialog.accept())
        alternative.click()
        expect(page).to_have_url(re.compile("site=" + target))
        expect(prompt).to_have_value("")


def check_saved_journey(page, url, site, request):
    page.goto(f"{url.rstrip('/')}/investigate?site={site}&request={request}")
    page.get_by_text("Open journey", exact=False).first.click()
    expect(page.get_by_text("Locked sighting", exact=True)).to_be_visible()
    views = page.get_by_role("group", name="Journey view")
    if views.is_visible():
        views.get_by_role("button", name="Timeline", exact=True).click()
    expect(page.get_by_text("Reviewed timeline", exact=True)).to_be_visible()
    start = page.locator('.journey-review input[type="datetime-local"]').first
    if not start.is_visible():
        page.locator(".journey-review details > summary").filter(has_text="Investigation scope").first.click()
    start.fill("2026-12-25T12:55:01")
    menu = page.get_by_role("button", name="Navigation menu")
    if menu.is_visible() and menu.get_attribute("aria-expanded") != "true":
        menu.click()
    page.get_by_role("navigation").get_by_role("link", name="Storage").click()
    if menu.is_visible() and menu.get_attribute("aria-expanded") != "true":
        menu.click()
    page.get_by_role("navigation").get_by_role("link", name="Search").click()
    expect(start).to_have_value("2026-12-25T12:55:01")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:5177")
    parser.add_argument("--site", required=True)
    parser.add_argument("--journey-search", help="Search request with an existing saved journey")
    parser.add_argument("--channel", default="msedge")
    options = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=options.channel)
        for width in (1440, 390):
            page = browser.new_page(viewport={"width": width, "height": 900})
            page.set_default_timeout(8000)
            check_workspace(page, options.url, options.site)
            if options.journey_search:
                check_saved_journey(page, options.url, options.site, options.journey_search)
            page.close()
            print(f"Archive workspace checks passed at {width}px")
