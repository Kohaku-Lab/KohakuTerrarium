"""The C++ libraries of Microsoft that some compiled packages need on Windows."""

import ctypes
import sys

DOWNLOAD = "https://aka.ms/vs/17/release/vc_redist.x64.exe"


def missing_cpp_runtime() -> str:
    """What to install when this Windows lacks them; empty when that is not the reason."""
    if sys.platform != "win32":
        return ""
    try:
        ctypes.WinDLL("msvcp140.dll")
    except OSError:
        return (
            "This Windows lacks the Microsoft Visual C++ Redistributable. Install it "
            f"from {DOWNLOAD} and start KT again."
        )
    return ""


__all__ = ["missing_cpp_runtime"]
