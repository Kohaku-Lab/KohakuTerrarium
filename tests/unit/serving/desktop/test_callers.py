"""Only the page of KT calls its window (``own_call.js`` is tested beside the page)."""

import re
import threading
import tomllib
from types import SimpleNamespace

import pytest

from kohakuterrarium.serving.desktop import callers
from kohakuterrarium.serving.desktop.links import AppLinks
from tests.helpers.scripts import ROOT


class _Window:
    """A window of pywebview whose page answers what ``says`` makes of the question."""

    def __init__(self, says):
        self.says, self.asked = says, []

    def run_js(self, script):
        self.asked.append(script)
        return self.says(re.search(r"return (\"[^\"]{10,}\")", script)[1])


def _nonce(text):
    return text.strip('"')


def _broken(_text):
    raise RuntimeError("the window has gone")


@pytest.fixture
def bridge():
    handed = []
    util = SimpleNamespace(js_bridge_call=lambda *call: handed.append(call))
    return SimpleNamespace(util=util, handed=handed)


def _calls(bridge, window, name="open_external"):
    bridge.util.js_bridge_call(window, name, ["https://a.test"], "41")
    for thread in threading.enumerate():
        if thread.name == "desktop-call":
            thread.join(10)


@pytest.mark.parametrize(
    ("says", "home", "passes"),
    [
        (_nonce, "http://127.0.0.1:8001/", True),
        # What a strange page can say: nothing, or something it made up.
        (lambda _text: "", "http://127.0.0.1:8001/", False),
        (lambda _text: None, "http://127.0.0.1:8001/", False),
        (lambda _text: "true", "http://127.0.0.1:8001/", False),
        (_broken, "http://127.0.0.1:8001/", False),
        (_nonce, None, False),
    ],
)
def test_a_call_is_handed_on_once_the_page_of_kt_knows_it(bridge, says, home, passes):
    window = _Window(says)
    links = AppLinks(window)
    if home:
        links.set_home(home)
    callers.only_own_page(bridge, window, links)
    _calls(bridge, window)
    made = [(window, "open_external", ["https://a.test"], "41")]
    assert bridge.handed == (made if passes else [])


def test_each_window_is_asked_for_its_own_address_as_it_is_now(bridge):
    """Fault: the page is shut out after KT came back at another address."""
    first, second = _Window(_nonce), _Window(_nonce)
    for window, port in ((first, 8001), (second, 8002)):
        links = AppLinks(window)
        callers.only_own_page(bridge, window, links)
        links.set_home(f"http://127.0.0.1:{port}/")
        if window is first:
            moved = links
    moved.set_home("http://127.0.0.1:8003/")
    _calls(bridge, first)
    _calls(bridge, second)
    assert '"http://127.0.0.1:8003"' in first.asked[0]
    assert '"http://127.0.0.1:8002"' in second.asked[0]
    assert len(bridge.handed) == 2
    # A picture window offers nothing, so nobody is asked.
    picture = _Window(None)
    _calls(bridge, picture)
    assert bridge.handed[-1][0] is picture


def test_the_question_comes_with_the_installed_package():
    """Fault: no window opens, since the wheel has only the files that are listed."""
    setup = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    shipped = setup["tool"]["setuptools"]["package-data"]
    assert callers._QUESTION.name in shipped["kohakuterrarium.serving.desktop"]
