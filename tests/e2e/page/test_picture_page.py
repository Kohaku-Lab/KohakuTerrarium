"""A picture a creature draws, from the chat to the page of the pearls.

It draws a logo and draws it again: one pearl of two versions, seen beside each
other, looked into with the wheel, the keys and two buttons, downloaded by its name and
found on the page of all pearls, where the two projects called ``src`` are told apart.
"""

import re

import pytest

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(180)

SHOWN = 30_000
LOGO = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 20">'
    '<rect width="40" height="20" fill="{colour}"/></svg>'
)
DRAW = (
    "[/canvas]\n@@action=make\n@@kind=image\n@@path=logo.svg\n"
    "@@title=Hill logo\n[canvas/]"
)

# Which part of the picture lies at a place on the screen, as shares of its size.
PART_AT = """(one, [x, y]) => {
  const box = one.getBoundingClientRect()
  return [(x - box.left) / box.width, (y - box.top) / box.height]
}"""


def test_a_logo_is_drawn_twice_compared_and_found(tmp_path, browser):
    script = [
        {"match": "Draw", "response": DRAW},
        {"response": "Here it is."},
        {"match": "Greener", "response": DRAW},
        {"response": "Greener now."},
    ]
    kt = Kt(tmp_path / "home", script)
    painter = tmp_path / "painter"
    painter.mkdir()
    (painter / "config.yaml").write_text(
        "name: painter\nsystem_prompt: You draw.\ninput: {type: none}\n"
        "tool_format: bracket\ntools: [{name: canvas, type: builtin}]\n",
        encoding="utf-8",
    )
    shop, blog = (tmp_path / name / "src" for name in ("shop", "blog"))
    with kt.serve() as server:
        for folder in (blog, shop):
            folder.mkdir(parents=True)
            sid = server.post(
                "/api/sessions/active/creature",
                {"config_path": str(painter), "pwd": str(folder)},
            )["session_id"]
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            locale="en-US",
            accept_downloads=True,
        )
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=session/{sid}")

        def say(words, answer):
            page.locator(".kt-chat-composer textarea").fill(words)
            page.keyboard.press("Enter")
            page.get_by_text(answer).last.wait_for(timeout=SHOWN)

        (shop / "logo.svg").write_text(LOGO.format(colour="#a04020"), encoding="utf-8")
        say("Draw our logo", "Here it is.")
        (shop / "logo.svg").write_text(LOGO.format(colour="#104020"), encoding="utf-8")
        say("Greener please", "Greener now.")

        [pearl] = server.get("/api/pearls", refresh=True)["pearls"]
        assert (pearl["title"], pearl["latest"]) == ("Hill logo", 2)
        page.goto(
            f"{server.url}/?open=pearl/"
            f"{pearl['session']}/{pearl['creature']}/{pearl['pearl_id']}"
        )
        shown = page.locator("[data-test=pearl-image]:visible")
        shown.wait_for(timeout=SHOWN)
        wait_until_sync(
            lambda: shown.evaluate("one => one.getBoundingClientRect().width") > 300,
            what="a drawing without a size of its own to be shown large",
        )

        # What the wheel points at stays where it is.
        percent = page.locator("[data-test=picture-percent]:visible")
        whole = percent.inner_text()
        box = page.locator("[data-test=picture-stage]:visible").bounding_box()
        spot = [box["x"] + box["width"] * 0.6, box["y"] + box["height"] * 0.5]
        page.mouse.move(*spot)
        before = shown.evaluate(PART_AT, spot)
        for _ in range(8):
            page.mouse.wheel(0, -120)
        wait_until_sync(
            lambda: shown.bounding_box()["width"] > box["width"] * 1.5,
            what="a picture larger than its place",
        )
        assert shown.evaluate(PART_AT, spot) == pytest.approx(before, abs=0.02)
        page.mouse.down()
        page.mouse.move(spot[0] - 90, spot[1], steps=4)
        page.mouse.up()
        moved = shown.evaluate(PART_AT, [spot[0] - 90, spot[1]])
        assert moved == pytest.approx(before, abs=0.02)
        page.keyboard.press("0")
        assert percent.inner_text() == whole
        page.locator("[data-test=picture-original]:visible").click()
        assert percent.inner_text() == "100 %"
        page.locator("[data-test=picture-fit]:visible").click()
        assert percent.inner_text() == whole

        # The first one, and then both, one of them large.
        page.locator("[data-test=canvas-versions]:visible").click()
        page.locator("[data-test=canvas-version]").last.click()
        page.locator("[data-test=pearl-compare]").click()
        wait_until_sync(lambda: shown.count() == 2, what="both versions")
        assert len({one.get_attribute("src") for one in shown.all()}) == 2
        shown.last.click()
        page.locator("[data-kt-image-lightbox] img").wait_for(timeout=SHOWN)
        page.keyboard.press("Escape")
        page.locator("[data-kt-image-lightbox]").wait_for(state="detached")
        page.locator("[data-test=pearl-latest]").click()

        page.locator("[data-test=canvas-more]:visible").click()
        with page.expect_download() as download:
            page.get_by_text("Download", exact=True).click()
        assert download.value.suggested_filename == "Hill logo.svg"
        download.value.save_as(tmp_path / "saved.svg")
        saved = (tmp_path / "saved.svg").read_text(encoding="utf-8")
        assert saved == LOGO.format(colour="#104020")

        page.locator("[data-test=rail-nav-pearls]").click()
        tile = page.locator(".pearl-tile", has_text="Hill logo")
        tile.get_by_text("src (shop)").wait_for(timeout=SHOWN)
        small = tile.locator(".pearl-look img")
        wait_until_sync(
            lambda: small.evaluate("one => one.complete && one.naturalWidth") > 0,
            what="the small picture",
        )
        rail = page.locator("[data-test=project-row]")
        for above in ("shop", "blog"):
            rail.filter(has_text=re.compile(rf"src\s*{above}")).wait_for(timeout=SHOWN)
        assert errors == []
        context.close()
