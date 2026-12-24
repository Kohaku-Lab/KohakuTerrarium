"""The real browser of the page journeys."""

import os

import pytest

from kohakuterrarium.serving.web import WEB_DIST_DIR
from tests.helpers.browser_site import PAGE_NOT_BUILT, browsers_env


@pytest.fixture
def browser(monkeypatch):
    sync_api = pytest.importorskip("playwright.sync_api")
    if not (WEB_DIST_DIR / "index.html").is_file():
        pytest.skip(PAGE_NOT_BUILT)
    for name, value in browsers_env().items():
        monkeypatch.setenv(name, value)
    with sync_api.sync_playwright() as playwright:
        try:
            chromium = playwright.chromium.launch(
                executable_path=os.environ.get("KT_CHROMIUM_PATH") or None,
                # Scroll bars take their place, as in the browser of a person.
                ignore_default_args=["--hide-scrollbars"],
            )
        except sync_api.Error as e:
            pytest.skip(f"no Chromium for Playwright: {e}")
        yield chromium
        chromium.close()
