"""What people call the system this process runs on."""

import sys

_NAMES = {"win32": "Windows", "cygwin": "Windows", "darwin": "macOS"}


def system_name() -> str:
    """``Windows``, ``macOS``, ``Android`` or ``Linux``; another one as Python calls it."""
    if sys.platform == "android" or hasattr(sys, "getandroidapilevel"):
        return "Android"
    if sys.platform.startswith("linux"):
        return "Linux"
    return _NAMES.get(sys.platform, sys.platform)


__all__ = ["system_name"]
