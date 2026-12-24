"""A person in front of the two terminal surfaces: what they type, and what is shown.

Both work without a terminal: the full-screen TUI on a driver of Textual that
draws nothing, the inline CLI on a pipe and a sheet of paper.
"""

import asyncio
import html
import io
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.data_structures import Size
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output.vt100 import Vt100_Output
from textual import constants, events
from textual._context import active_app
from textual.drivers.headless_driver import HeadlessDriver
from textual.pilot import Pilot
from textual.widgets import Button, Tab

from tests.helpers.waiting import unfinished_tasks, wait_until

ANSI = re.compile(r"\x1b(\[[0-9;?<>=]*[ -/]*[@-~]|\][^\x07]*\x07|[()][0-9A-B]|[=>78])")
WAIT = 20.0


class ScreenDriver(HeadlessDriver):
    """The driver that Textual makes for an app in these tests."""

    newest: "ScreenDriver | None" = None

    def __init__(self, app, **options) -> None:
        super().__init__(app, **{**options, "size": (150, 50)})
        self.app = app
        type(self).newest = self


class FullScreen:
    """The full-screen TUI that runs now."""

    def __init__(self) -> None:
        ScreenDriver.newest = None

    @property
    def _app(self):
        return ScreenDriver.newest.app

    def text(self) -> str:
        """The words on the screen, in reading order, with single spaces."""
        if ScreenDriver.newest is None or not self._app.is_running:
            return ""
        active_app.set(self._app)
        picture = self._app.export_screenshot(simplify=True)
        words = " ".join(re.findall(r"<text[^>]*>([^<]*)</text>", picture))
        return " ".join(re.sub("[\u2500-\u259f]", " ", html.unescape(words)).split())

    def _state(self) -> str:
        """What is on the screen, and what the app and its widgets are busy with."""
        if ScreenDriver.newest is None:
            return "no app was started"
        if not self._app.is_running:
            return f"the app has ended, with {self._app._exception!r}"
        busy = [task for task in unfinished_tasks() if "_get_message" not in task]
        return "\n".join(
            [
                f"the screen: {self.text()}",
                f"in front: {self._app.screen_stack}",
                f"messages the app has not read: {self._app.message_queue_size}",
                *busy,
            ]
        )

    async def shows(self, *texts: str) -> None:
        for text in texts:
            try:
                await wait_until(
                    lambda: text in self.text(), timeout=WAIT, interval=0.1, what=text
                )
            except AssertionError as late:
                raise AssertionError(f"{late}; {self._state()}") from None

    async def type(self, text: str) -> None:
        """Paste ``text`` where the cursor is, and send it."""
        ScreenDriver.newest.process_message(events.Paste(text=text))
        await self.press("enter")

    async def press(self, *keys: str) -> None:
        await Pilot(self._app).press(*keys)

    async def click(self, label: str) -> None:
        """Click the tab or button of the screen in front that carries ``label``.

        A control that has no place on the screen yet cannot be clicked.
        """

        def found() -> list[Tab | Button]:
            controls = self._app.screen.query("Tab, Button")
            return [one for one in controls if label in str(one.label) and one.region]

        try:
            [control, *_] = await wait_until(found, timeout=WAIT, what=label)
        except AssertionError as late:
            raise AssertionError(f"{late}; {self._state()}") from None
        await Pilot(self._app).click(control)

    async def open_tab(self, label: str) -> None:
        """Click the tab, again when the row moved under the pointer, then the input."""

        def is_open() -> bool:
            tabs = self._app.screen.query("Tab.-active")
            return any(label in str(tab.label) for tab in tabs)

        for _ in range(5):
            await self.click(label)
            try:
                await wait_until(is_open, timeout=WAIT / 5, what=f"tab {label}")
                break
            except AssertionError:
                continue
        else:
            raise AssertionError(f"tab {label} does not open: {self.text()}")
        await Pilot(self._app).click("#input-box")


class _Paper(io.StringIO):
    encoding = "utf-8"

    def isatty(self) -> bool:
        return True


class Inline:
    """The inline CLI that runs now."""

    def __init__(self, pipe, paper: _Paper) -> None:
        self._pipe = pipe
        self._paper = paper
        self._read = 0

    def text(self) -> str:
        """Everything written since the last :meth:`turn_page`, without colours."""
        written = ANSI.sub(" ", self._paper.getvalue()[self._read :])
        return " ".join(written.split())

    def turn_page(self) -> None:
        self._read = len(self._paper.getvalue())

    async def shows(self, *texts: str) -> None:
        for text in texts:
            try:
                await wait_until(lambda: text in self.text(), timeout=WAIT, what=text)
            except AssertionError as late:
                raise AssertionError(
                    f"{late}; written: {self.text()[-3000:]}"
                ) from None

    async def type(self, text: str) -> None:
        self.turn_page()
        self._pipe.send_text(text)
        # Enter right behind the letters would count as a paste of several lines.
        await asyncio.sleep(0.05)
        self._pipe.send_text("\r")

    def press(self, keys: str) -> None:
        self._pipe.send_text(keys)


@contextmanager
def full_screen(monkeypatch: pytest.MonkeyPatch) -> Iterator[FullScreen]:
    driver = f"{ScreenDriver.__module__}:{ScreenDriver.__name__}"
    monkeypatch.setattr(constants, "DRIVER", driver)
    yield FullScreen()
    ScreenDriver.newest = None


@contextmanager
def inline(monkeypatch: pytest.MonkeyPatch) -> Iterator[Inline]:
    for name in ("TERM", "WT_SESSION", "COLORTERM"):
        monkeypatch.delenv(name, raising=False)
    paper = _Paper()
    output = Vt100_Output(paper, lambda: Size(rows=40, columns=150))
    with (
        create_pipe_input() as pipe,
        create_app_session(input=pipe, output=output),
        monkeypatch.context() as patch,
    ):
        patch.setattr(sys, "stdout", paper)
        yield Inline(pipe, paper)
