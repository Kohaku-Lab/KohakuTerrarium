"""Filesystem roots a folder browser starts from, listed without waiting on a stuck drive."""

import asyncio
import ctypes
import os
import string
import sys
import time
from concurrent.futures import Future
from pathlib import Path

from kohakuterrarium.utils.async_utils import start_in_daemon_thread

# Seconds a root has to answer before it is listed without an answer.
ANSWER_WAIT = 1.0


def assigned_roots() -> list[Path]:
    """Return the roots the operating system knows of, without touching any of them."""
    if sys.platform != "win32":
        return [Path("/")]
    mask = ctypes.windll.kernel32.GetLogicalDrives()
    return [
        Path(f"{letter}:/")
        for bit, letter in enumerate(string.ascii_uppercase)
        if mask >> bit & 1
    ]


class _Look:
    """One check of whether a root can be browsed; its answer may never come."""

    def __init__(self, root: Path) -> None:
        self.deadline = time.monotonic() + ANSWER_WAIT
        self.answer: Future[bool] = start_in_daemon_thread(os.path.isdir, root)

    @property
    def says_absent(self) -> bool:
        if not self.answer.done() or self.answer.cancelled():
            return False
        return self.answer.exception() is None and not self.answer.result()

    async def settle(self) -> None:
        """Return once the root has answered or its time to answer is over."""
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            return
        answered = asyncio.wrap_future(self.answer)
        try:
            await asyncio.wait({answered}, timeout=remaining)
            if answered.done() and not answered.cancelled():
                answered.exception()
        finally:
            answered.cancel()


class BrowseRoots:
    """The roots worth offering, with the latest look at each kept between listings.

    An assigned root is left out only when its latest look found nothing there,
    such as an optical drive without a disc. One that has not answered stays in.
    """

    def __init__(self) -> None:
        self._looks: dict[Path, _Look] = {}

    def known(self) -> list[Path]:
        """List the roots from earlier looks alone."""
        return [
            root
            for root in assigned_roots()
            if root not in self._looks or not self._looks[root].says_absent
        ]

    async def refresh(self) -> list[Path]:
        """List the roots after a new look at each, waiting up to ``ANSWER_WAIT``.

        A root whose previous look is still unanswered is not looked at again.
        """
        looks: dict[Path, _Look] = {}
        for root in assigned_roots():
            look = self._looks.get(root)
            if look is None or look.answer.done():
                look = self._looks[root] = _Look(root)
            looks[root] = look
        await asyncio.gather(*(look.settle() for look in looks.values()))
        return [root for root, look in looks.items() if not look.says_absent]
