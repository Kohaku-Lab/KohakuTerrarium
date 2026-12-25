"""A page on the canvas, written as models write pages, in the real page of KT.

It shows a picture of the working folder, keeps what it stores, copies, leads to
the web in a tab of its own, says what it cannot load and loads it once the user
allows it, wears the look of KT when it asks for it, and is still whole as a downloaded file without KT.
"""

import io
import re

import pytest
from PIL import Image

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
ACCENT = "rgb(90, 79, 207)"
DARK_GROUND = "rgb(34, 31, 29)"
PAGE = """<!doctype html><html><head><style>
* { box-sizing: border-box } body { margin: 0; background: #faf7f0 }
#full { width: 100vw; height: 100vh } #card { background: var(--kt-surface, #123456) }
</style></head><body><div id="full"></div>
<img id="lake" src="photos/lake.png" onerror="this.alt = 'gone'">
<img id="none" src="photos/none.png" onerror="this.alt = 'gone'">
<img id="unnamed" onerror="this.alt = 'gone'">
<p id="card">card</p><b id="count"></b><button id="add">Add</button>
<button id="copy">Copy</button> <button id="export">Export</button>
<img id="tile" src="https://tiles.example/1.png">
<button id="own" style="background: #fff; color: #eee">Own</button>
<button id="theme" style="background: #fff; color: var(--kt-fg)">Theme</button> <a href="https://example.org/more">More</a>
<p id="now">waiting</p>
<script>
const URL = "https://weather.example/now", parent = document.body
const count = document.getElementById("count")
const show = () => { count.textContent = localStorage.getItem("count") || "0" }
document.getElementById("add").onclick = () => {
  localStorage.count = Number(localStorage.count || 0) + 1; show() }
document.getElementById("copy").onclick = () => navigator.clipboard.writeText("the total")
document.getElementById("export").onclick = () => {
  const link = document.createElement("a"); link.download = "count.csv"
  link.href = window.URL.createObjectURL(new Blob(["count"])); link.click() }
document.getElementById("unnamed").src = "photos/sec" + "ret.png"
show()
fetch(URL).then((got) => got.text()).then((text) => { now.textContent = text }, () => {})
</script></body></html>"""


DRESSED = """<!doctype html><html><head>
<link rel="stylesheet" href="kohaku-gems">
<style>#own { background: rgb(1, 2, 3) }</style></head>
<body><main class="kg-page"><button class="kg-btn main" id="save">Save</button>
<button class="kg-btn main" id="own">Own</button></main></body></html>"""


def _picture(path, colour):
    out = io.BytesIO()
    Image.new("RGB", (40, 30), colour).save(out, "PNG")
    path.write_bytes(out.getvalue())


def test_a_page_works_as_models_write_it(tmp_path, browser):
    kt = Kt(tmp_path / "home", [{"response": "ok"}])
    folder, photos = tmp_path / "painter", kt.work / "photos"
    folder.mkdir()
    photos.mkdir()
    (folder / "config.yaml").write_text(
        "name: painter\nsystem_prompt: You help.\ninput: {type: none}\n",
        encoding="utf-8",
    )
    _picture(photos / "lake.png", "blue")
    _picture(photos / "secret.png", "red")

    def is_drawn(frame, name="#lake"):
        image = frame.locator(name)
        wait_until_sync(
            lambda: image.evaluate("one => one.naturalWidth") == 40, what="the picture"
        )

    with kt.serve() as server:
        sid = server.post(
            "/api/sessions/active/creature",
            {"config_path": str(folder), "pwd": str(kt.work)},
        )["session_id"]
        [one] = server.get(f"/api/sessions/active/{sid}")["creatures"]
        server.post(
            f"/api/sessions/{sid}/creatures/{one['creature_id']}/pearls",
            {"kind": "page", "title": "Lake", "content": PAGE},
        )
        [pearl] = server.get("/api/pearls", refresh=True)["pearls"]
        at = f"{pearl['session']}/{pearl['creature']}/{pearl['pearl_id']}"
        context = browser.new_context(
            viewport={"width": 1000, "height": 800},
            locale="en-US",
            color_scheme="dark",
            accept_downloads=True,
        )
        context.grant_permissions(["clipboard-read"], origin=server.url)
        tile = (photos / "lake.png").read_bytes()
        context.route(
            "https://tiles.example/**",
            lambda route: route.fulfill(body=tile, content_type="image/png"),
        )
        context.route(
            "https://weather.example/now",
            lambda route: route.fulfill(
                body="18 degrees", headers={"Access-Control-Allow-Origin": "*"}
            ),
        )
        context.route(
            "https://example.org/more", lambda route: route.fulfill(body="more")
        )
        page = context.new_page()
        page.goto(f"{server.url}/?open=pearl/{at}")
        frame = page.frame_locator("[data-test=app-frame-iframe]")

        # The dark theme gives the names it is asked for; the page's own light
        # ground reaches every edge and its controls are light too.
        frame.locator("#card").wait_for(timeout=SHOWN)
        is_drawn(frame)
        root = frame.locator("html")
        assert root.evaluate("one => one.scrollWidth - innerWidth") <= 0
        assert root.evaluate("one => getComputedStyle(one).colorScheme") == "light"
        ground = "one => getComputedStyle(one).backgroundColor"
        assert frame.locator("#card").evaluate(ground) != "rgb(18, 52, 86)"
        assert root.evaluate(ground) == "rgba(0, 0, 0, 0)", "the body paints it all"

        # Words of the theme are dark on a white button; a colour of the page's own stays.
        ink = "one => getComputedStyle(one).color"
        wait_until_sync(
            lambda: frame.locator("#theme").evaluate(ink) == "rgb(46, 42, 38)",
            what="the words on the white button",
        )
        assert frame.locator("#own").evaluate(ink) == "rgb(238, 238, 238)"

        # A missing picture is the page's to handle, and a page gets no picture
        # that it does not name.
        for name in ("#none", "#unnamed"):
            wait_until_sync(
                lambda: frame.locator(name).get_attribute("alt") == "gone",
                what=f"the page to hear that {name} did not load",
            )
        trouble = page.locator("[data-test=app-frame-error]")
        trouble.get_by_text("tiles.example").wait_for(timeout=SHOWN)
        assert frame.locator("#tile").evaluate("one => one.naturalWidth") == 0
        trouble.get_by_role("button", name="Allow here").click()
        # One press opened every host the page wanted, for requests too.
        frame.locator("#now", has_text="18 degrees").wait_for(timeout=SHOWN)
        is_drawn(frame, "#tile")
        assert trouble.get_by_role("button", name="Allow here").count() == 0
        with page.expect_download() as download:
            frame.locator("#export").click()
        assert download.value.suggested_filename == "count.csv"

        for _ in range(2):
            frame.locator("#add").click()
        frame.locator("#copy").click()
        wait_until_sync(
            lambda: page.evaluate("navigator.clipboard.readText()") == "the total",
            what="the copied text",
        )
        with context.expect_page() as opened:
            frame.locator("a").click()
        opened.value.wait_for_url("https://example.org/more")
        opened.value.close()

        def is_kept():
            newest = server.get(f"/api/pearls/{at}")["pearl"]["versions"][-1]
            kept = server.get(f"/api/pearls/{at}/versions/{newest['version_id']}")
            return kept["state"].get("localStorage") == {"count": "2"}

        wait_until_sync(is_kept, what="the count to be kept")
        page.reload()
        frame.locator("#count", has_text=re.compile("^2$")).wait_for(timeout=SHOWN)

        is_drawn(frame, "#tile")

        # The list of all pearls shows the page as it is now, and changes nothing in it.
        shelf = context.new_page()
        shelf.goto(f"{server.url}/?open=pearls")
        small = shelf.frame_locator(".pearl-tile iframe")
        small.locator("#count", has_text=re.compile("^2$")).wait_for(timeout=SHOWN)
        is_drawn(small, "#tile")
        is_drawn(small)
        small.locator("#now", has_text="18 degrees").wait_for(timeout=SHOWN)
        shelf.locator(".pearl-tile").click()
        shelf.locator("[data-test=app-frame-iframe]").wait_for(timeout=SHOWN)
        shelf.close()

        def download_to(name):
            page.locator("[data-test=canvas-more]:visible").click()
            with page.expect_download() as download:
                page.get_by_text("Download", exact=True).click()
            download.value.save_as(tmp_path / name)
            return tmp_path / name

        saved = download_to("saved.html")

        # A page that names KT's look has it, on the ground of the theme; what the
        # page says itself wins, and the downloaded file brings the look along.
        server.post(
            f"/api/sessions/{sid}/creatures/{one['creature_id']}/pearls",
            {"kind": "page", "title": "Dressed", "content": DRESSED},
        )
        [dressed] = [
            made
            for made in server.get("/api/pearls", refresh=True)["pearls"]
            if made["title"] == "Dressed"
        ]
        page.goto(
            f"{server.url}/?open=pearl/"
            f"{dressed['session']}/{dressed['creature']}/{dressed['pearl_id']}"
        )
        frame.locator("#save").wait_for(timeout=SHOWN)
        assert frame.locator("#save").evaluate(ground) == ACCENT
        assert frame.locator("#own").evaluate(ground) == "rgb(1, 2, 3)"
        assert frame.locator("body").evaluate(ground) == DARK_GROUND
        assert page.locator("[data-test=app-frame-error]").count() == 0
        saved_dressed = download_to("dressed.html")

    alone = context.new_page()
    alone.goto(saved_dressed.as_uri())
    assert alone.locator("#save").evaluate(ground) == ACCENT
    alone.close()

    alone = context.new_page()
    alone.goto(saved.as_uri())
    is_drawn(alone)
    assert alone.locator("#count").inner_text() == "2"
    context.close()
