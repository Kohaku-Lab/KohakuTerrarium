"""E2E journey: a person looks at every page of a new KT and sees no plain fault.

``kt serve`` runs with the settings of a first day. In a real Chromium the
person opens the pages of the menu, the window of a new session and every
settings page, in a narrow window with the larger text in German and on a
phone. ``_plain_faults.js`` says what is wrong with each: words or signs on
each other, tiny words, things out of the window. The graph is left out. No settings
page moves when its scroll bar comes.

Then they open a session: the tab they are on has one colour with what lies
under it, however wide the column at the left is, and in no width of the window
does the bar change by itself or cut the name.

Needs what ``test_page.py`` needs.
"""

import io
from pathlib import Path

import pytest
from PIL import Image

from tests.e2e._kt import Kt

pytestmark = pytest.mark.timeout(240)

FAULTS = Path(__file__).with_name("_plain_faults.js").read_text(encoding="utf-8")
SHOWN = 30_000

SETTINGS = [
    "appearance",
    "notifications",
    "startup",
    "remote",
    "providers",
    "models",
    "mcp",
    "modules",
    "runtime",
    "computer",
    "account",
    "sites",
    "software",
    "setup",
    "storage",
    "audit",
]
# What stands still before it is measured: nothing loads and nothing moves.
SETTLED = """() => document.querySelector("#app > *:not(.boot)")
  && !document.querySelector(".el-loading-mask, .i-carbon-circle-dash")
  && document.getAnimations().every((a) => a.playState !== "running" || a.effect.getTiming().iterations === Infinity)"""


# How much narrower the part of a settings page that scrolls gets when its scroll bar comes.
SHIFT = """() => {
  const beside = document.querySelector("[data-settings-layout]").lastElementChild
  const scrolls = (el) => el.offsetParent && getComputedStyle(el).overflowY === "auto"
  const part = [beside, ...beside.querySelectorAll("*")].find(scrolls)
  if (!part) return "nothing scrolls"
  for (const child of part.children) child.style.display = "none"
  const short = part.clientWidth
  part.append(Object.assign(document.createElement("div"), { style: "height: 5000px" }))
  return part.scrollHeight > part.clientHeight ? short - part.clientWidth : "nothing scrolls"
}"""


def _look(page, name: str, found: dict) -> None:
    page.wait_for_load_state("networkidle", timeout=SHOWN)
    page.wait_for_function(SETTLED, timeout=SHOWN)
    if faults := page.evaluate(FAULTS):
        found[name] = faults


def _reader(browser, server, width: int, phone: bool):
    context = browser.new_context(
        viewport={"width": width, "height": 800},
        color_scheme="dark",
        reduced_motion="reduce",
        has_touch=phone,
        is_mobile=phone,
    )
    context.add_init_script(
        "localStorage.setItem('kt-reading-size', 'larger');"
        "localStorage.setItem('kt-locale', 'de')"
    )
    page = context.new_page()
    page.set_default_timeout(SHOWN)
    page.goto(server.url)
    return page


def test_no_page_shows_a_plain_fault(tmp_path, browser):
    found: dict[str, list[str]] = {}
    with Kt(tmp_path, [{"response": "Yes."}]).serve() as server:
        for width, phone in ((1024, False), (390, True)):
            page = _reader(browser, server, width, phone)
            at = "phone" if phone else "narrow window"
            nav = "touch-nav" if phone else "rail-nav"
            page.locator(f"[data-test^={nav}-]").first.wait_for()
            for item in page.locator(f"[data-test^={nav}-]").all():
                item.click()
                _look(page, f"{item.get_attribute('data-test')}, {at}", found)
            if not phone:
                page.locator("[data-test=rail-new-session]").click()
                page.locator("[role=dialog]").first.wait_for()
                _look(page, f"new session, {at}", found)
            for name in SETTINGS:
                page.goto(f"{server.url}/?open=settings/{name}")
                _look(page, f"settings {name}, {at}", found)
                if not phone and (shift := page.evaluate(SHIFT)):
                    found[f"scroll bar of settings {name}, {at}"] = [str(shift)]
            page.context.close()
    assert found == {}


HEADER = "[data-test=session-v2] header:has([data-test^=v2-tab-])"
# How often the bar folds or unfolds its tabs within ten frames, and what of the name is cut off.
BAR = """(header) => new Promise((done) => {
  const bar = document.querySelector(header)
  const name = bar.querySelector(".truncate")
  const nav = bar.querySelector("nav")
  let [turns, frames, last] = [0, 0, nav.offsetWidth]
  const look = () => {
    if (nav.offsetWidth !== last) turns += 1
    last = nav.offsetWidth
    if (++frames < 10) requestAnimationFrame(look)
    else done([turns, Math.max(0, name.scrollWidth - name.clientWidth)])
  }
  requestAnimationFrame(look)
})"""


def _seam(page) -> list[tuple]:
    """The colours above and below the foot of the active tab, where they differ."""
    tab = page.locator(f"{HEADER} [role=tab][aria-selected=true]")
    box = tab.bounding_box()
    shot = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
    foot = round(box["y"] + box["height"])
    left, right = round(box["x"]), round(box["x"] + box["width"])
    pairs = [
        (shot.getpixel((x, foot - 2)), shot.getpixel((x, foot + 2)))
        for x in (left + 4, (left + right) // 2, right - 4)
    ]
    return [pair for pair in pairs if pair[0] != pair[1]]


def test_the_bar_of_a_session_is_one_with_its_page_and_stands_still(tmp_path, browser):
    with Kt(tmp_path, [{"response": "Yes."}]).serve() as server:
        creature = tmp_path / "clerk"
        creature.mkdir()
        (creature / "config.yaml").write_text(
            "name: clerk\nsystem_prompt: You help.\n", encoding="utf-8"
        )
        server.post(
            "/api/sessions/active/creature",
            {"config_path": str(creature), "pwd": str(tmp_path)},
        )
        page = browser.new_page(color_scheme="dark", reduced_motion="reduce")
        page.set_default_timeout(SHOWN)
        page.goto(server.url)
        page.get_by_role("button", name="Running", exact=True).click()
        page.locator("[draggable]", has_text="clerk").click()
        bar = page.locator(HEADER)
        bar.wait_for()

        seams = {}
        for column in (180, 320, 520):
            page.evaluate(
                "(w) => ['members', 'ws.files'].forEach((c) =>"
                " localStorage.setItem(`kt.v2.${c}${c === 'members' ? '.w' : 'W'}idth`, w))",
                str(column),
            )
            page.reload()
            for tab in ("chat", "status", "workspace", "debug", "settings"):
                bar.locator(f"[data-test=v2-tab-{tab}]").click()
                bar.locator(f"[data-test=v2-tab-{tab}][aria-selected=true]").wait_for()
                page.wait_for_function(SETTLED)
                if seam := _seam(page):
                    seams[f"{tab}, column of {column}"] = seam
        assert seams == {}

        restless = {}
        for tab in ("chat", "status"):
            bar.locator(f"[data-test=v2-tab-{tab}]").click()
            for width in range(900, 1300, 16):
                page.set_viewport_size({"width": width, "height": 800})
                # It may fold once, for the new width.
                turns, cut = page.evaluate(BAR, HEADER)
                if turns > 1 or cut:
                    restless[f"{tab}, window of {width}"] = turns, cut
        assert restless == {}
