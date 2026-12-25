"""The browser of a node: whether creatures have it, its program, and its logins."""

import asyncio
from collections.abc import Awaitable
from dataclasses import asdict
from typing import Any

from kohakuterrarium.browser.driver.playwright import PlaywrightDriver
from kohakuterrarium.browser.kept.browser import KeptBrowser, kept_browser
from kohakuterrarium.browser.kept.window import has_screen
from kohakuterrarium.browser.program.here import CHROMIUM, ONE_APP, PROGRAM
from kohakuterrarium.computer.settings import load_settings, save_settings
from kohakuterrarium.errors import KTError
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# A download goes on after its call; the state of the program tells how it goes.
_going_on: set[asyncio.Task] = set()


@node_op("browser.settings")
async def read(service: Any) -> dict[str, Any]:
    """The switch, the program there is, and the logins that are kept."""
    kept = _kept(service)
    settings = await asyncio.to_thread(load_settings)
    program = await asyncio.to_thread(PROGRAM.state)
    taken = await asyncio.to_thread(kept.folder.program, PROGRAM.usable())
    with_logins = await asyncio.to_thread(kept.folder.with_logins)
    logins = {
        "program": taken,
        "used": bool(with_logins),
        "elsewhere": [name for name in with_logins if name != taken],
        "signing_in": kept.signing_in,
        "signing_in_here": kept.signing_in_here > 0,
        "signed_in_to": sorted(kept.signed_in_to),
        "window": has_screen(),
    }
    return {"open": settings.browser, "program": asdict(program), "logins": logins}


@node_op("browser.save")
async def save(service: Any, *, open: bool) -> dict[str, Any]:
    """Open the browser for every creature, or not; running ones follow by themselves."""
    await asyncio.to_thread(save_settings, {"browser": open})
    return await read(service)


@node_op("browser.use")
async def use(service: Any, *, program: str) -> dict[str, Any]:
    """Take another of the browsers that are there; its logins are its own."""
    await _kept(service).use(program)
    return await read(service)


@node_op("browser.set_up")
async def set_up(service: Any, *, chromium: bool = True) -> dict[str, Any]:
    """Begin to fetch what is missing and return at once.

    Without ``chromium`` only what an installed browser needs to be driven is fetched.
    Where that one keeps the user's own from opening, Chromium is taken once it is there,
    unless the browser is in use then.
    """
    _go_on(_get(_kept(service), chromium))
    # one turn, so that the answer already says that it is being fetched
    await asyncio.sleep(0.05)
    return await read(service)


@node_op("browser.remove")
async def remove(service: Any) -> dict[str, Any]:
    """Delete the Chromium that was fetched."""
    await _kept(service).close()
    await PROGRAM.remove()
    return await read(service)


@node_op("browser.sign_in")
async def sign_in(service: Any) -> dict[str, Any]:
    """Open a window of the browser with the kept logins on the screen of this node."""
    await _kept(service).sign_in()
    return await read(service)


@node_op("browser.signed_in")
async def signed_in(service: Any) -> dict[str, Any]:
    """Close that window; creatures use what was signed in to."""
    await _kept(service).close_window()
    return await read(service)


@node_op("browser.empty")
async def empty(service: Any) -> dict[str, Any]:
    """Forget every login that is kept."""
    await _kept(service).empty()
    return await read(service)


def is_setting_up() -> bool:
    """Whether the browser is being fetched now."""
    return bool(_going_on)


def _kept(service: Any) -> KeptBrowser:
    return kept_browser(service.engine.data_dir, PlaywrightDriver())


async def _get(kept: KeptBrowser, chromium: bool) -> None:
    await PROGRAM.set_up(chromium)
    if chromium and ONE_APP and not (kept.running or kept.signing_in):
        await kept.use(CHROMIUM)


def _go_on(work: Awaitable[None]) -> None:
    async def run() -> None:
        try:
            await work
        except KTError as exc:
            logger.warning("The browser could not be fetched", error=str(exc))

    task = asyncio.create_task(run())
    _going_on.add(task)
    task.add_done_callback(_going_on.discard)


__all__ = [
    "empty",
    "is_setting_up",
    "read",
    "remove",
    "save",
    "set_up",
    "sign_in",
    "signed_in",
    "use",
]
