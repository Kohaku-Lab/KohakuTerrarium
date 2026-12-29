"""The output of a command that may write without an end: only its newest part is kept."""

import ctypes
import os
import struct
import sys
import tempfile
from ctypes import wintypes
from typing import Any

from kohakuterrarium.core.jobs.output import LINES
from kohakuterrarium.utils.process.command_output import OutputDecoder

if sys.platform == "win32":
    import msvcrt

KEPT_BYTES = 256_000
FILE_BYTES = 4_000_000

# Orders to a file system of Windows: leave out empty parts, and empty this part.
_SET_SPARSE, _SET_ZERO = 0x900C4, 0x980C8


class NewestText:
    """The newest part of a text that grows without an end."""

    def __init__(self) -> None:
        self._kept = ""
        # How long the whole text is, in characters.
        self.end = 0

    def add(self, text: str) -> None:
        self.end += len(text)
        self._kept = "".join(
            (self._kept + text)[-KEPT_BYTES:].splitlines(keepends=True)[-LINES:]
        )

    def skip(self, count: int) -> None:
        """So much of the text is not known."""
        self.end += count
        self._kept = ""

    def since(self, after: int | None) -> tuple[int, str]:
        """The kept text from ``after`` on (None: all of it), and where it begins."""
        first = self.end - len(self._kept)
        start = first if after is None else min(max(after, first), self.end)
        return start, self._kept[start - first :]


class NewestOutput:
    """A file that a command writes to through ``writer``; what was read gives its space
    back each time that is much.

    ``read`` takes in what is new; a program left behind by the command may write until
    ``close``. Elsewhere than on Windows what is written in the moment the file is
    emptied is lost.
    """

    def __init__(self) -> None:
        if sys.platform == "win32":
            # Gone with the last program that has it open.
            self._file: Any = tempfile.NamedTemporaryFile(buffering=0)
            self.writer = os.open(self._file.name, os.O_WRONLY | os.O_TEMPORARY)
            _order(self._file, _SET_SPARSE)
        else:
            number, name = tempfile.mkstemp()
            self._file = open(number, "r+b", buffering=0)
            self.writer = os.open(name, os.O_WRONLY | os.O_APPEND)
            os.unlink(name)
        self._at = 0
        # Up to here the file is empty (Windows).
        self._freed = 0
        self._decoder = OutputDecoder()
        self.text = NewestText()

    def started(self) -> None:
        """The command has the file: no other program gets it from here."""
        os.close(self.writer)

    def read(self, ended: bool = False) -> bool:
        """Take in what was written, to the last byte when the command ``ended``; whether
        that was more than is kept of it."""
        size = os.fstat(self._file.fileno()).st_size
        skipped = max(0, size - self._at - KEPT_BYTES)
        if skipped:
            self._at += skipped
            self.text.skip(skipped)
            self._decoder = OutputDecoder()
        self._file.seek(self._at)
        new = self._file.read(max(0, size - self._at))
        self._at += len(new)
        if self._at - self._freed >= FILE_BYTES:
            new += self._free()
        text = self._decoder.decode(new, ended)
        if skipped:
            text = text[text.find("\n") + 1 :]
        self.text.add(text)
        return bool(skipped)

    def _free(self) -> bytes:
        """Empty what was read; what the command wrote until this moment."""
        # Programs of Git write nothing to a file they may only append to, so on
        # Windows the place where the next one writes has to stay.
        if sys.platform == "win32":
            _order(self._file, _SET_ZERO, struct.pack("=qq", self._freed, self._at))
            self._freed = self._at
            return b""
        late = self._file.read(KEPT_BYTES)
        self._file.truncate(0)
        self._at = 0
        return late

    def since(self, after: int | None) -> tuple[int, str]:
        """As :meth:`NewestText.since` has it."""
        return self.text.since(after)

    def close(self) -> None:
        """Let go of the file; the kept text stays."""
        self._file.close()


def _order(file: Any, order: int, about: bytes = b"") -> None:
    """Windows: an order to the file system; one that does not know it does nothing."""
    control = ctypes.WinDLL("kernel32").DeviceIoControl
    control.argtypes = (
        *(wintypes.HANDLE, wintypes.DWORD, ctypes.c_char_p, wintypes.DWORD),
        *(ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p),
    )
    handle, answered = msvcrt.get_osfhandle(file.fileno()), wintypes.DWORD()
    control(
        *(handle, order, about, len(about)),
        *(None, 0, ctypes.byref(answered), None),
    )
