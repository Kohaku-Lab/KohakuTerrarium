"""The real browser of the page journeys, and what KT said last when a test fails."""

import os
from contextlib import contextmanager

import pytest

from kohakuterrarium.serving.web import WEB_DIST_DIR
from tests.e2e import _words
from tests.helpers.browser.site import PAGE_NOT_BUILT, browsers_env

# WebKit has no switch for its sound. Nothing a page plays may be heard on this computer.
SILENT = """(() => {
  const { play } = HTMLMediaElement.prototype
  HTMLMediaElement.prototype.play = function () { this.muted = true; return play.call(this) }
  if (!window.AudioNode) return
  const { connect } = AudioNode.prototype
  AudioNode.prototype.connect = function (to, ...rest) {
    return to instanceof AudioDestinationNode ? to : connect.call(this, to, ...rest)
  }
})()"""


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    if report.failed:
        report.sections += _words.last_words()
    if call.when == "teardown":
        _words.forget_ended()
    return report


@pytest.fixture
def browser(monkeypatch):
    with _launched(monkeypatch, "Chromium") as chromium:
        yield chromium


@pytest.fixture(params=["Chromium", "WebKit"])
def each_browser(request, monkeypatch):
    """Each engine that shows KT, for what they lay out differently."""
    with _launched(monkeypatch, request.param) as one:
        yield one


@contextmanager
def _launched(monkeypatch, kind: str):
    sync_api = pytest.importorskip("playwright.sync_api")
    if not (WEB_DIST_DIR / "index.html").is_file():
        pytest.skip(PAGE_NOT_BUILT)
    for name, value in browsers_env().items():
        monkeypatch.setenv(name, value)
    how = {}
    if kind == "Chromium":
        how["executable_path"] = os.environ.get("KT_CHROMIUM_PATH") or None
        # Scroll bars take their place, as in the browser of a person.
        how["ignore_default_args"] = ["--hide-scrollbars"]
        how["args"] = ["--mute-audio"]
    with sync_api.sync_playwright() as playwright:
        try:
            one = getattr(playwright, kind.lower()).launch(**how)
        except sync_api.Error as e:
            pytest.skip(f"no {kind} for Playwright: {e}")
        if kind != "Chromium":
            _keep_silent(one)
        _words.watch(one)
        yield one
        one.close()


def _keep_silent(browser) -> None:
    make = browser.new_context

    def new_context(**options):
        context = make(**options)
        context.add_init_script(SILENT)
        return context

    def new_page(**options):
        return new_context(**options).new_page()

    browser.new_context, browser.new_page = new_context, new_page
