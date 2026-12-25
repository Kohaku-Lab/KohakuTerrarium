"""ktui in the process of the test, on emulated screens, and the person before them."""

import asyncio
import sys
from collections.abc import Awaitable, Callable
from contextlib import contextmanager

import pytest
from kohakutui import App

from kohakuterrarium.terminal.ktui.shell import shell as ktui_shell
from tests.helpers.waiting import wait_until


class Screen:
    """An emulated terminal and the person before it."""

    def __init__(self, app: App) -> None:
        self.app = app

    def __contains__(self, words: str) -> bool:
        return words in "\n".join((*self.app.history(), *self.app.screen()))

    async def shows(self, *words: str) -> None:
        for one in words:
            try:
                await wait_until(lambda: one in self, what=repr(one), timeout=40)
            except AssertionError as late:
                screen = "\n".join(self.app.screen())
                raise AssertionError(f"{late}\n{screen}") from None

    async def type(self, text: str) -> None:
        self.enter(text)
        # The composer takes typed text at the pace of a person.
        await asyncio.sleep(0.05 + 0.012 * len(text))

    def enter(self, text: str) -> None:
        """Type what ends this screen."""
        self.app.inject({"text": text}, {"key": "enter"})


async def _sit(sitting: Callable[[Screen], Awaitable[None]], screen: Screen) -> None:
    """ktui waits for its user for ever, so what they miss ends the test at once."""
    try:
        await sitting(screen)
    except Exception as missed:
        for task in asyncio.all_tasks() - {asyncio.current_task()}:
            task.cancel(str(missed))
        raise


@contextmanager
def at_the_terminal(*sittings: Callable[[Screen], Awaitable[None]]):
    """Each screen that ktui opens is used by the next of ``sittings``."""
    left, ran = list(sittings), []

    def terminal(**given) -> App:
        app = App(backend="test", size=(110, 32), **given)
        ran.append(asyncio.ensure_future(_sit(left.pop(0), Screen(app))))
        return app

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ktui_shell, "App", terminal)
        patch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
        try:
            yield
        finally:
            for sitting in ran:
                if sitting.done() and not sitting.cancelled():
                    sitting.result()
    assert not left
