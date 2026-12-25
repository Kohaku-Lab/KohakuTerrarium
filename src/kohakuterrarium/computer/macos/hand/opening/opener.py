"""Open what a step names behind the windows of the user, and wait for its window."""

import asyncio
import threading
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.computer.behind.hand.driver import Answer, Driver
from kohakuterrarium.computer.macos.hand.desk import MacDesk
from kohakuterrarium.computer.macos.hand.names import names_in
from kohakuterrarium.computer.macos.hand.opening.find import (
    BROWSERS,
    Found,
    address_of,
    find,
    is_apples,
)
from kohakuterrarium.computer.macos.hand.owners import Owners, Step
from kohakuterrarium.computer.macos.hand.sight import OTHER

WINDOW_S, ASK_EVERY_S = 20.0, 0.1
# These run once for the whole Mac, or take a second start over into the first one.
ONCE = BROWSERS | {"finder", "system settings", "app store", "mail", "messages"}
# A second TextEdit would open the documents again that the user has open in the first.
NOTHING_FROM_BEFORE = ("-ApplePersistenceIgnoreState", "YES")
NOT_FOUND = (
    "there is no app, file or address {text!r} here{near}; give the whole path, or look "
    "with a `run` step for what is installed"
)
RAN_ALREADY = (
    "{name} was already running, so that one opened it, maybe in a window of the user: "
    "computer_look with `window` shows it"
)
NO_WINDOW = (
    "no new window came within {seconds:g} s; it may be an app without one, slow, or in "
    "a window the user has open"
)


class OpenError(Exception):
    """Nothing was opened; the text says why."""


class Opener:
    """Opens apps, files and addresses for one desk."""

    def __init__(
        self,
        api,
        desk: MacDesk,
        owners: Owners,
        driver: Driver,
        stop: threading.Event,
    ) -> None:
        self._api, self._desk, self._owners = api, desk, owners
        self._driver = driver
        self._stop = stop

    async def open(self, step: dict[str, Any], folder: Path) -> dict[str, Any]:
        """Open it, and return as ``text`` what the creature should know about it.

        Where a step says that KohakuTerrarium has a ``kept`` browser, a website is not
        opened: ``browser`` says which address belongs there, and in what place.
        """
        text, arguments = step["text"], step.get("arguments", "")
        found = await asyncio.to_thread(
            find, text, arguments, folder, self._api.default_app
        )
        if found is None:
            raise OpenError(NOT_FOUND.format(text=text, near=""))
        if step.get("kept"):
            address = await asyncio.to_thread(address_of, found)
            if address is not None:
                place = self._desk.for_a_browser()
                return {"browser": {"address": address, "bounds": place}}
        known = {window.id for window in self._desk.windows()}
        began = self._owners.begin(names=names_in(f"'{found.app or found.name}'"))
        try:
            shared = await self._start(found, began)
            seconds = step.get("timeout", WINDOW_S)
            if await self._window_came(known, seconds):
                return {"text": f"{found.name} is open"}
        finally:
            self._owners.end(began)
        if shared:
            return {"text": RAN_ALREADY.format(name=found.name)}
        return {"text": NO_WINDOW.format(seconds=seconds)}

    async def _start(self, found: Found, step: Step) -> bool:
        """Start it; whether an app took it that already ran for the user."""
        before = await asyncio.to_thread(self._running, found.app)
        busy = any(self._desk.holds_the_users(process) for process in before)
        alone = Path(found.app).stem.lower() not in ONCE
        values: dict[str, Any] = {"name": found.app or found.name}
        arguments = list(found.arguments)
        if busy and alone:
            values["creates_new_application_instance"] = True
            if is_apples(found.app):
                arguments += NOTHING_FROM_BEFORE
        if found.things:
            values["urls"] = list(found.things)
        if arguments:
            values["additional_arguments"] = arguments
        said = await self._driver.ask("launch_app", **values)
        if not said.ok:
            raise OpenError(_why(found, said))
        process = said.about.get("pid") or 0
        if process:
            self._owners.opened(step, process, process not in before)
        return process in before

    def _running(self, app: str) -> set[int]:
        return self._api.running_from(app) if app else set(self._api.running())

    async def _window_came(self, known: set[int], seconds: float) -> bool:
        until = time.monotonic() + seconds
        while time.monotonic() < until and not self._stop.is_set():
            for window in self._desk.windows():
                if window.id not in known and window.kind != OTHER and window.title:
                    return True
            await asyncio.sleep(ASK_EVERY_S)
        return False


def _why(found: Found, said: Answer) -> str:
    if said.about.get("error") in ("APP_NOT_INSTALLED", "APP_NAME_AMBIGUOUS"):
        near = ", ".join(said.about.get("suggestions") or ())
        near = f" (there is {near})" if near else ""
        return NOT_FOUND.format(text=found.name, near=near)
    return f"{found.name!r} did not open: {said.text or 'no reason was given'}"
