"""Fixtures of the browser unit tests: scripted sessions, and a real Chromium page.

Browser-backed tests skip cleanly when Playwright or its Chromium is missing.
"""

import os

import pytest

from kohakuterrarium.browser.session import lifecycle, reading, tab_ops
from tests.helpers.browser_session import make, shop, show
from tests.helpers.browser_site import browsers_env


@pytest.fixture
async def new(tmp_path, monkeypatch):
    """Makes sessions over the scripted driver: ``new(setup, **options)``.

    Each is closed after the test and must leave no browser running.
    """
    for module in (lifecycle, reading, tab_ops):
        monkeypatch.setattr(module, "CALL_MARGIN_S", 0.05)
    monkeypatch.setattr(lifecycle, "PROBE_TIMEOUT_S", 0.05)
    made = []

    def start(setup=shop, **options):
        made.append(make(tmp_path, setup, **options))
        return made[-1]

    yield start
    for session, driver in made:
        await session.close()
        assert driver.alive() == []


@pytest.fixture
async def shown(new):
    """A session that has shown ``PAGE`` to the agent, and that page."""
    return await show(new)


@pytest.fixture
def chromium_page(monkeypatch):
    """A blank 1280x800 page in a headless Chromium, closed after the test."""
    sync_api = pytest.importorskip("playwright.sync_api")
    for name, value in browsers_env().items():
        monkeypatch.setenv(name, value)
    with sync_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(
                executable_path=os.environ.get("KT_CHROMIUM_PATH") or None
            )
        except Exception as exc:
            pytest.skip(f"no Chromium for Playwright: {exc}")
        try:
            yield browser.new_page(viewport={"width": 1280, "height": 800})
        finally:
            browser.close()
