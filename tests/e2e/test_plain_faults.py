"""E2E journey: a person looks at every page of a new KT and sees no plain fault.

``kt serve`` runs with the settings of a first day. In a real Chromium the
person opens the pages of the menu, the window of a new session and every
settings page, in a narrow window with the larger text in German and on a
phone. ``_plain_faults.js`` says what is wrong with each: words or signs on
each other, tiny words, things out of the window. The graph is left out.

Needs what ``test_page.py`` needs.
"""

from pathlib import Path

import pytest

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
            page.context.close()
    assert found == {}
