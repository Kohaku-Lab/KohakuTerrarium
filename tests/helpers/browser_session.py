"""Browser sessions over the scripted driver, and the pages they show.

``make`` builds a session and its driver; ``show`` also takes the first
snapshot, so that the refs of ``PAGE`` are known to the agent. The fixtures
``new`` and ``shown`` of ``tests/unit/browser/conftest.py`` close them.
"""

import asyncio
import re
from typing import Any

from kohakuterrarium.browser.options import BrowserOptions
from kohakuterrarium.browser.session import BrowserSession
from tests.helpers.browser_driver import ScriptedDriver, ScriptedPage

PAGE = (
    '- heading "Shop" [level=1] [ref=e1]\n'
    '- button "Buy" [ref=e2]\n'
    '- textbox "Name" [ref=e3]\n'
    '- link "Next" [ref=e4]:\n'
    "  - /url: /next"
)
CLICK = {"kind": "click", "ref": "e2"}
WRAPPED = re.compile(r"<page_content [^>]*>.*?\n</page_content>", re.DOTALL)


def shop(browser) -> None:
    page = browser.page
    page._url = "http://shop.test/"
    page.snapshot_text = PAGE
    page.title_text = "Shop"


def make(
    tmp_path, setup=shop, given: dict[str, Any] | None = None, **options
) -> tuple[BrowserSession, ScriptedDriver]:
    """A session with short timeouts; ``given`` are further arguments of ``BrowserSession``."""
    closed = {"allow_loopback": False, "allow_private": False}
    values = {"action_timeout_s": 0.3, "nav_timeout_s": 0.5, **closed, **options}
    driver = ScriptedDriver(setup)
    arguments = {
        "downloads_dir": tmp_path / "downloads",
        "driver": driver,
        "close_stage_timeout": 0.1,
        "settle_grace": 0.001,
        **(given or {}),
    }
    return BrowserSession(BrowserOptions.from_mapping(values), **arguments), driver


async def show(new, setup=shop, **more) -> tuple[BrowserSession, ScriptedPage]:
    """A session of the fixture ``new`` after its first snapshot, and the page it shows."""
    session, driver = new(setup, **more)
    await session.snapshot()
    return session, driver.browser.page


async def proxied_get(session: BrowserSession, host: str) -> None:
    """A request for ``host`` through the session's proxy, as a page would make it."""
    reader, writer = await asyncio.open_connection(
        "127.0.0.1", session._stack.proxy.port
    )
    writer.write(f"GET http://{host}/ HTTP/1.1\r\nHost: {host}\r\n\r\n".encode())
    await writer.drain()
    await reader.read()
    writer.close()


def outside(text: str) -> str:
    """``text`` with every wrapper element removed."""
    return WRAPPED.sub("", text)


def inside(text: str) -> str:
    """Only the wrapped parts of ``text``."""
    return "\n".join(WRAPPED.findall(text))


def slices(value: str, size: int = 8) -> list[str]:
    """Every part of ``value`` that is ``size`` characters long."""
    return [value[i : i + size] for i in range(len(value) - size + 1)]
