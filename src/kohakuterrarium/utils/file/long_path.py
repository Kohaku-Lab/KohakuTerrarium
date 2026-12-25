"""Paths longer than Windows takes by itself: 260 characters, 258 for a program's folder."""

import ctypes
import os
import sys
from pathlib import Path

from kohakuterrarium.errors import ComputerRefusedError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

TOO_DEEP = "too_deep"
# The longest folder CreateProcess starts a program in, whatever Windows is set to.
PROGRAM_FOLDER_MOST = 258
_TOO_DEEP = (
    "Windows starts no program in a folder whose path is longer than 258 characters: "
    "{path}. Its files can be used all the same. For commands, move the folder to a "
    "shorter path, or run them in a folder further up."
)
# The first Windows with long paths, and ``IsLongPathAwareProcess`` in the fourth byte
# of the process environment block.
_FIRST_BUILD = 15063
_FLAGS_AT, _LONG_PATH_AWARE = 3, 0x80


def allow_long_paths() -> bool:
    """Let this process use paths of any length; whether it can.

    Programs it starts decide for themselves. Elsewhere than on Windows there is
    nothing to do.
    """
    if sys.platform != "win32":
        return True
    if sys.getwindowsversion().build < _FIRST_BUILD:
        return False
    try:
        system = ctypes.WinDLL("ntdll")
        system.RtlGetCurrentPeb.restype = ctypes.c_void_p
        block = system.RtlGetCurrentPeb()
        ctypes.c_ubyte.from_address(block + _FLAGS_AT).value |= _LONG_PATH_AWARE
        system.RtlAreLongPathsEnabled.restype = ctypes.c_ubyte
        return bool(system.RtlAreLongPathsEnabled())
    except (AttributeError, OSError) as error:
        logger.debug("Long paths not available", error=str(error))
        return False


def program_folder(folder: str | Path) -> str:
    """``folder`` as a program can be started in it (blocking).

    On Windows one that is too long goes by its short names, where the disk keeps some;
    else ``ComputerRefusedError`` says so.
    """
    text = str(folder)
    if sys.platform != "win32":
        return text
    whole = os.path.abspath(text)
    if len(whole) <= PROGRAM_FOLDER_MOST or not os.path.isdir(whole):
        return text
    if len(short := _short_names(whole)) <= PROGRAM_FOLDER_MOST:
        return short
    raise ComputerRefusedError(TOO_DEEP, _TOO_DEEP.format(path=text))


def _short_names(whole: str) -> str:
    """``whole`` by the 8.3 names of its folders, as far as they have some."""
    ask = ctypes.WinDLL("kernel32").GetShortPathNameW
    size = ask(whole, None, 0)
    held = ctypes.create_unicode_buffer(size + 1)
    return held.value if size and ask(whole, held, size + 1) else whole


__all__ = ["PROGRAM_FOLDER_MOST", "TOO_DEEP", "allow_long_paths", "program_folder"]
