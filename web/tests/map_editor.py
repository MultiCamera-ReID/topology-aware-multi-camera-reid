"""Use a disposable two-camera run with one linked pair. Writes revisions."""

import os

from playwright.sync_api import expect, sync_playwright


def check(page):
    url = os.environ["SCOUT_WEB_URL"]
    run = os.environ["MAP_TEST_RUN"]
    base = url + "/v1/runs/" + run
    snapshot = page.request.get(base + "/topology").json()
    page.set_default_timeout(7000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url + "/map?run=" + run)

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("Edit map & revisions")
    pin = page.locator(".mapPin").first
    pin.focus()
    pin.press("ArrowRight")
    box = pin.bounding_box()
    x, y = box["x"] + 18, box["y"] + 18
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 35, y + 25, steps=5)
    page.mouse.up()
    assert pin.bounding_box()["x"] > box["x"] + 25
    expect(page.get_by_text("Layout only", exact=False)).to_be_visible()
    page.locator(".mapEdit input[type=file]").set_input_files(
        dict(
            name="plan.svg",
            mimeType="image/svg+xml",
            buffer=(
                b'<svg xmlns="http://www.w3.org/2000/svg" width="300" '
                b'height="200"><rect width="50" height="100"/></svg>'
            ),
        )
    )
    click("Calibrate scale")
    board = page.locator(".planBoard")
    for x in [50, 150]:
        board.click(position=dict(x=x, y=100))
    click("Set scale")
    click("Save immutable revision")
    expect(page.get_by_text("Scoring version", exact=False)).to_contain_text(
        snapshot["graph"]["id"][:12]
    )
    selected = page.get_by_label("Map revision")
    layout = selected.input_value()
    page.get_by_label("Direction rule").select_option("link")
    click("Copy straight-line distance")
    expect(page.get_by_role("button", name="Save immutable revision")).to_be_disabled()
    page.get_by_role("checkbox", name="I verified", exact=False).check()
    expect(page.get_by_role("button", name="Save immutable revision")).to_be_enabled()
    page.get_by_label("Direction rule").select_option("blocked")
    click("Save immutable revision")
    # A second layout with the same rules retrieves the immutable review.
    expect(page.locator(".mapEdit [role=status]")).to_have_text("")
    page.get_by_role("button", name="Reassociate saved tracks").or_(
        page.get_by_role("heading", name="Association review")
    ).first.wait_for()
    expect(page.locator(".mapEdit [role=status]")).to_have_text("")
    if page.get_by_role("button", name="Reassociate saved tracks").count():
        click("Reassociate saved tracks")
    expect(page.get_by_text("2 tracks changed groups", exact=False)).to_be_visible()
    key = selected.input_value()
    click("Revert to previous")
    expect(selected).to_have_value(layout)
    expect(page.get_by_label("Direction rule")).to_have_value("")
    expect(page.locator(".planBoard img")).to_be_visible()
    page.reload()
    click("Edit map & revisions")
    selected.select_option(key)
    expect(page.get_by_text("2 tracks changed groups", exact=False)).to_be_visible()
    page.set_viewport_size(dict(width=390, height=850))
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert page.request.get(base + "/topology").json() == snapshot
    for invalid in [
        b"<svg><script>alert(1)</script></svg>",
        b'<svg><image href="file:///etc/passwd"/></svg>',
        b"%PDF-invalid",
    ]:
        assert page.request.post(base + "/maps/plan", data=invalid).status == 422
    assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        check(browser.new_page())
        browser.close()
