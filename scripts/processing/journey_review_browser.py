"""Exercise an indexed review on a disposable site with local SCOUT recordings.

Use two submitted searches for the same footage, one pinned to a published
revision and one with map use off. The fixture needs partial coverage, repeated
visits, two cameras, and at least one camera without a location. Supply JSON
with site, on and off request IDs, other camera ID, and a reference result
containing media_id, track_id and revision_id. The run saves a new review.
"""

import argparse
import json
import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser(
    description=(
        "Verify R8g against two existing indexed searches on a "
        "disposable site. Writes a saved review."
    ),
)
parser.add_argument(
    "--fixture",
    type=Path,
    required=True,
    help=(
        "JSON containing site, pinned request on, map-off request off, "
        "reference media and other camera ID."
    ),
)
parser.add_argument("--url", default="http://127.0.0.1:5192")
parser.add_argument("--output", type=Path, default=Path("artifacts/r8g"))
args = parser.parse_args()
root = args.output
root.mkdir(exist_ok=True, parents=True)
data = json.loads(args.fixture.read_text(encoding="utf-8-sig"))
base = args.url.rstrip("/")
site = data["site"]
api = f"{base}/v2/sites/{site}"
request = data["on"]
ref = data["reference"]
ref_id = ref["track_id"]


def url(request_id):
    return f"{base}/investigate?site={site}&request={request_id}"


def review(page):
    return page.get_by_role("region", name="Person investigation", exact=True)


def timeline(page):
    return review(page).get_by_role("region", name="Journey timeline")


def footage(page):
    return review(page).get_by_role("region", name="Selected footage")


def map_panel(page):
    return review(page).get_by_role("region", name="Journey map", exact=True)


def show(page, label):
    review(page).get_by_role("button", name=re.compile("^" + label)).click()


def row(page, id):
    return timeline(page).locator(f'button[data-visit="{id}"]')


def marker(page, id):
    return map_panel(page).locator(f'button[data-visit="{id}"]')


def response_json(response):
    assert response.ok, response.text()
    return response.json()


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge")
    context = browser.new_context(
        viewport={"width": 1480, "height": 960}, accept_downloads=True
    )
    page = context.new_page()
    page.set_default_timeout(25000)
    page.add_init_script("""(() => {
      window.exportLines = [];
      const draw = CanvasRenderingContext2D.prototype.fillText;
      CanvasRenderingContext2D.prototype.fillText = function (text, ...args) {
        window.exportLines.push(String(text));
        return draw.call(this, text, ...args);
      };
    })()""")
    before = response_json(page.request.get(api + "/topology"))
    setting = response_json(page.request.get(api + "/topology/search"))
    page.goto(url(request))
    page.locator(f'[id$="-hit-{ref["media_id"]}"]').get_by_role(
        "button", name="Lock person", exact=True
    ).click()
    expect(review(page).get_by_role("heading", name="Locked sighting")).to_be_visible()
    expect(map_panel(page).locator("button[data-visit]")).to_have_count(1)
    expect(footage(page)).to_have_attribute("data-visit", ref_id)
    review(page).get_by_role(
        "button", name="Review indexed coverage", exact=True
    ).click()
    with page.expect_response(
        lambda response: response.url.endswith("/evaluate")
    ) as loaded:
        review(page).get_by_role(
            "button", name="Find further sightings", exact=True
        ).click()
    evaluated = response_json(loaded.value)
    result = evaluated["result"]
    show(page, "Review next sighting")
    expect(footage(page).get_by_role("button", name="Accept sighting")).to_be_visible()
    assert result["topology_revision"] > 0 and any(
        row["missing_seconds"] for row in result["coverage"]
    )
    ref_actual = result["reference"]
    repeat = next(
        row
        for row in result["candidates"]
        if row["camera_id"] == ref_actual["camera_id"]
        and row["observed_at"] != ref_actual["observed_at"]
    )
    other = next(
        row for row in result["candidates"] if row["camera_id"] == data["other"]
    )
    rejected = next(
        row
        for row in result["candidates"]
        if row["track_id"] not in {repeat["track_id"], other["track_id"]}
    )
    for accepted in (repeat, other):
        show(page, "Possible sightings")
        row(page, accepted["track_id"]).click()
        expect(footage(page)).to_have_attribute("data-visit", accepted["track_id"])
        expect(marker(page, accepted["track_id"])).to_have_attribute(
            "aria-pressed", "true"
        )
        footage(page).get_by_role("button", name="Accept sighting", exact=True).click()
        expect(row(page, accepted["track_id"])).to_have_attribute(
            "aria-pressed", "true"
        )
    show(page, "Possible sightings")
    row(page, rejected["track_id"]).click()
    footage(page).get_by_role("button", name="Reject sighting", exact=True).click()
    expect(row(page, rejected["track_id"])).to_have_attribute("aria-pressed", "true")
    navigation = page.get_by_role("navigation")
    navigation.get_by_role("link", name="Storage", exact=True).click()
    navigation.get_by_role("link", name="Search", exact=True).click()
    expect(footage(page)).to_have_attribute("data-visit", rejected["track_id"])
    review(page).get_by_role("button", name="Undo decision", exact=True).click()
    expect(
        footage(page).get_by_role("button", name="Reject sighting", exact=True)
    ).to_have_attribute("aria-pressed", "false")
    expect(
        footage(page).get_by_role("button", name="Accept sighting", exact=True)
    ).to_have_attribute("aria-pressed", "false")
    # A deliberate acceptance before rejection changes the expected Undo result.
    footage(page).get_by_role("button", name="Accept sighting", exact=True).click()
    footage(page).get_by_role("button", name="Reject sighting", exact=True).click()
    review(page).get_by_role("button", name="Undo decision", exact=True).click()
    expect(
        footage(page).get_by_role("button", name="Accept sighting", exact=True)
    ).to_have_attribute("aria-pressed", "true")
    review(page).get_by_role("button", name="Undo decision", exact=True).click()
    expect(footage(page)).to_have_attribute("data-visit", rejected["track_id"])
    footage(page).get_by_role("button", name="Reject sighting", exact=True).click()
    show(page, "Reviewed route")
    ordering = sorted(
        [ref_actual, repeat, other],
        key=lambda row: (row["observed_at"], row["track_id"]),
    )
    assert timeline(page).locator("button[data-visit]").evaluate_all(
        "rows => rows.map(row => row.dataset.visit)"
    ) == [item["track_id"] for item in ordering]
    for index, item in enumerate(ordering, 1):
        row_text = row(page, item["track_id"]).inner_text()
        assert item["camera"] in row_text
        assert (item["location"] or "Location unassigned") in row_text
        assert (
            page.evaluate(
                "(args) => new Date(args[0]).toLocaleString(undefined,"
                "{timeZone:args[1],timeZoneName:'short'})",
                [item["observed_at"], evaluated["timezone"]],
            )
            in row_text
        )
        assert marker(page, item["track_id"]).evaluate(
            "button => button.firstChild.textContent"
        ) == str(index)
    show(page, "Zoom journey map in")
    show(page, "Fit route")
    row(page, ordering[0]["track_id"]).click()
    show(page, "Next")
    expect(footage(page)).to_have_attribute("data-visit", ordering[1]["track_id"])
    show(page, "Previous")
    expect(footage(page)).to_have_attribute("data-visit", ordering[0]["track_id"])
    marker(page, repeat["track_id"]).click()
    expect(row(page, repeat["track_id"])).to_have_attribute("aria-pressed", "true")
    expect(footage(page)).to_have_attribute("data-visit", repeat["track_id"])
    repeat_video = footage(page).locator("video")
    assert repeat["revision_id"] in repeat_video.get_attribute("src")
    page.wait_for_function(
        "document.querySelector('.journey-view-footage video')?.readyState >= 1"
    )
    repeat_video.evaluate("(video) => video.play()")
    page.wait_for_function(
        "document.querySelector('.journey-view-footage video')?.currentTime > 0"
    )
    repeat_video.evaluate("(video) => video.pause()")
    review(page).get_by_role("button", name="Back to results", exact=True).click()
    expect(review(page)).not_to_be_visible()
    page.get_by_role("button", name="Resume locked journey").click()
    expect(footage(page)).to_have_attribute("data-visit", repeat["track_id"])
    with page.expect_response(
        lambda response: (
            response.url.endswith("/review") and response.request.method == "PUT"
        )
    ) as saved_response:
        review(page).get_by_role(
            "button", name="Save reviewed journey", exact=True
        ).click()
    saved = response_json(saved_response.value)
    assert saved["decisions"] == {
        repeat["track_id"]: "accepted",
        other["track_id"]: "accepted",
        rejected["track_id"]: "rejected",
    }
    expect(
        review(page).get_by_text(re.compile("^Saved review · expires"))
    ).to_be_visible()
    show(page, "Print or export journey")
    export = page.get_by_role("dialog", name="Journey export preview")
    expect(export.get_by_role("img")).to_be_visible()
    lines = page.evaluate("window.exportLines")
    assert any(saved["timezone"] in line for line in lines) and "Coverage gaps" in lines
    assert any(line.startswith("Saved review ") for line in lines)
    assert all(" ? Location" not in line for line in lines)
    assert any("Location unassigned" in line for line in lines)
    visits = [
        line
        for line in lines
        if line.endswith("|  Reference") or line.endswith("|  Accepted sighting")
    ]
    assert len(visits) == 3 and all(
        line.startswith(str(i) + ". ") for i, line in enumerate(visits, 1)
    ), visits
    for visit, line in zip(ordering, visits, strict=True):
        assert (
            visit["camera"] in line
            and (visit["location"] or "Location unassigned") in line
        )
        assert ("|  Reference" in line) == (visit["track_id"] == ref_id)
    page.evaluate("window.print = () => { window.printRequested = true; }")
    export.get_by_role("button", name="Print journey", exact=True).click()
    assert page.evaluate("window.printRequested")
    page.emulate_media(media="print")
    printed = page.locator(".journey-print")
    expect(printed.locator("li")).to_have_count(len(ordering))
    expect(printed.get_by_text("Coverage gaps", exact=True)).to_be_visible()
    expect(page.locator(".arc")).to_be_hidden()
    expect(printed.locator("canvas")).to_be_visible()
    for index, visit in enumerate(ordering):
        expect(printed.locator("li").nth(index)).to_contain_text(visit["camera"])
    output = page.pdf(path=str(root / "journey-print.pdf"), format="A4")
    assert output.startswith(b"%PDF") and len(output) > 10000
    page.emulate_media(media="screen")
    for kind, signature in (("PNG", bytes([137, 80, 78, 71])), ("PDF", b"%PDF")):
        with page.expect_download() as export_file:
            export.get_by_role("button", name="Download " + kind, exact=True).click()
        path = root / ("r8g-reviewed." + kind.lower())
        export_file.value.save_as(path)
        assert path.read_bytes().startswith(signature) and path.stat().st_size > 10000
    export.get_by_role("button", name="Close preview", exact=True).click()
    page.screenshot(path=str(root / "r8g-desktop.png"))
    assert response_json(page.request.get(api + "/topology")) == before
    assert response_json(page.request.get(api + "/topology/search")) == setting
    print(
        "Desktop review passed with repeated visits, synchronized "
        "footage, tab persistence, undo, save and PNG/PDF export.",
        flush=True,
    )

    page.evaluate(
        "(key) => sessionStorage.removeItem(key)", f"personreid-locked:{site}:{request}"
    )
    page.goto(f"{base}/history?site={site}")
    page.locator(f'a[href$="&request={request}"]').click()
    with page.expect_response(
        lambda response: response.url.endswith("/journeys/" + saved["id"])
    ) as reopened:
        page.get_by_role("button", name=re.compile("^Open journey")).first.click()
    assert response_json(reopened.value)["decisions"] == saved["decisions"]
    expect(timeline(page).locator("button[data-visit]")).to_have_count(3)
    review(page).get_by_text(re.compile("^Reviewed scope and evidence details")).click()
    expect(review(page).get_by_text("Coverage gaps", exact=True).first).to_be_visible()
    show(page, "Change person")
    expect(review(page)).not_to_be_visible()
    page.get_by_role("button", name="Use as locked sighting", exact=True).first.click()
    expect(footage(page)).not_to_have_attribute("data-visit", ref_id)
    show(page, "Unlock person")
    expect(review(page)).not_to_be_visible()

    compact = browser.new_context(viewport={"width": 390, "height": 850}).new_page()
    off = data["off"]
    compact.set_default_timeout(25000)
    compact.route(
        f"**/archive/{ref['revision_id']}/playback?*",
        lambda route: route.fulfill(status=404, body="Unavailable"),
    )
    compact.goto(url(off))
    compact.locator(f'[id$="-hit-{ref["media_id"]}"]').get_by_role(
        "button", name="Lock person", exact=True
    ).click()
    expect(
        map_panel(compact).get_by_text("Camera diagram · schematic positions")
    ).to_be_visible()
    expect(map_panel(compact).locator("button[data-visit]")).to_have_count(1)
    review(compact).get_by_role(
        "button", name="Review indexed coverage", exact=True
    ).click()
    with compact.expect_response(
        lambda response: response.url.endswith("/evaluate")
    ) as off_evaluated:
        review(compact).get_by_role(
            "button", name="Find further sightings", exact=True
        ).click()
    off_result = response_json(off_evaluated.value)["result"]
    assert off_result["topology_revision"] == 0 and off_result["layout"] == {}
    nav = review(compact).get_by_role("group", name="Journey view", exact=True)
    nav.get_by_role("button", name="Timeline", exact=True).click()
    row(compact, ref_id).click()
    expect(nav.get_by_role("button", name="Footage", exact=True)).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(
        footage(compact).get_by_text("Footage unavailable", exact=False)
    ).to_be_visible()
    compact.unroute(f"**/archive/{ref['revision_id']}/playback?*")
    footage(compact).get_by_role("button", name="Retry clip", exact=True).click()
    compact.wait_for_function(
        "document.querySelector('.journey-view-footage video')?.readyState >= 1"
    )
    nav.get_by_role("button", name="Map", exact=True).click()
    expect(marker(compact, ref_id)).to_have_attribute("aria-pressed", "true")
    compact.screenshot(path=str(root / "r8g-mobile.png"))
    nav.get_by_role("button", name="Timeline", exact=True).click()
    expect(row(compact, ref_id)).to_have_attribute("aria-pressed", "true")
    nav.get_by_role("button", name="Map", exact=True).click()
    assert compact.locator("body").evaluate(
        "(body) => body.scrollWidth <= innerWidth + 1"
    )
    print(
        "History reopen, map-off single-visit diagram, narrow tabs and "
        "unavailable clip recovery passed."
    )
