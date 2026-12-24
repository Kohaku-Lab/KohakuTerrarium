"""The C++ libraries of Microsoft that some compiled packages need on Windows."""

import ctypes
import sys
from collections.abc import Callable

from kohakuterrarium.utils.install.words import NO_CPP_RUNTIME

DOWNLOAD = "https://aka.ms/vs/17/release/vc_redist.x64.exe"


def missing_cpp_runtime(say: Callable[..., str] = str.format) -> str:
    """What to install when this Windows lacks them; empty when that is not the reason.

    In English, or as ``say`` says it.
    """
    if sys.platform != "win32":
        return ""
    try:
        ctypes.WinDLL("msvcp140.dll")
    except OSError:
        return say(NO_CPP_RUNTIME, url=DOWNLOAD)
    return ""


__all__ = ["missing_cpp_runtime"]
