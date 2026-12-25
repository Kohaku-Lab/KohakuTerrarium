"""Stand-in Windows drives for tests, including one that does not answer."""

import ctypes
import os
import re
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

# Seconds a look at a stuck drive blocks when the test never releases it.
STUCK_LIMIT = 10.0

_DRIVE_ROOT = re.compile(r"([A-Za-z]):[\\/]?")


class FakeDrives:
    """Replaces the machine's drive letters for the length of a ``with`` block.

    ``present`` drives answer at once, ``empty`` ones hold no medium, ``broken``
    ones raise an ``OSError`` through ``Path`` methods while ``os.path`` still
    answers as if they were absent, and a look at a ``stuck`` one blocks until
    the block ends. Only bare drive roots are faked; deeper paths stay real.
    """

    def __init__(
        self, present: str = "", *, empty: str = "", broken: str = "", stuck: str = ""
    ) -> None:
        self.present = present
        self.broken = broken
        self.stuck = stuck
        self.assigned = sorted(set(present + empty + broken + stuck))
        self.looks: list[str] = []
        self.gave_up = False
        self._released = threading.Event()
        self._patch = pytest.MonkeyPatch()

    @property
    def still_stuck(self) -> bool:
        """Whether a stuck drive was looked at and is still blocked."""
        return (
            not self._released.is_set()
            and not self.gave_up
            and any(drive in self.stuck for drive in self.looks)
        )

    def _look(self, path, *, raises: bool) -> bool | None:
        """Whether the drive root is there, or ``None`` for any other path."""
        match = _DRIVE_ROOT.fullmatch(os.fspath(path))
        if match is None:
            return None
        drive = match[1].upper()
        self.looks.append(drive)
        if drive in self.stuck and not self._released.wait(STUCK_LIMIT):
            self.gave_up = True
        if drive in self.broken and raises:
            raise OSError(f"{drive}: is locked")
        return drive in self.present

    def _fake(
        self, owner, name: str, *, raises: bool, answer=lambda path, there: there
    ):
        real = getattr(owner, name)

        def look_first(path, *args, **kwargs):
            there = self._look(path, raises=raises)
            return real(path, *args, **kwargs) if there is None else answer(path, there)

        self._patch.setattr(owner, name, look_first)

    def __enter__(self) -> "FakeDrives":
        mask = sum(1 << (ord(drive) - ord("A")) for drive in self.assigned)
        kernel32 = SimpleNamespace(GetLogicalDrives=lambda: mask)
        self._patch.setattr(sys, "platform", "win32")
        self._patch.setattr(
            ctypes, "windll", SimpleNamespace(kernel32=kernel32), raising=False
        )
        for name in ("exists", "isdir"):
            self._fake(os.path, name, raises=False)
        for name in ("exists", "is_dir"):
            self._fake(Path, name, raises=True)
        self._fake(Path, "resolve", raises=True, answer=lambda path, there: path)
        self._fake(Path, "iterdir", raises=True, answer=lambda path, there: iter(()))
        return self

    def release(self) -> None:
        """Let the stuck drives answer that nothing is there."""
        self._released.set()

    def __exit__(self, *_exc) -> None:
        self.release()
        self._patch.undo()
