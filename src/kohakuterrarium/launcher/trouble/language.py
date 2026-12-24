"""The language this system shows to its user."""

import ctypes
import locale
import os
import re
import subprocess
import sys

DEFAULT = "en"
# also the order of the translations of a sentence
LANGUAGES = ("zh-TW", "zh-CN", "ja", "ko", "de")

_TRADITIONAL = {"tw", "hk", "mo", "hant"}


def closest(tag: str) -> str:
    """The language for a tag such as ``zh_TW.UTF-8`` or ``ja-JP``, else English."""
    parts = re.split(r"[-_.@]", tag.lower())
    base = parts[0]
    if base == "zh":
        base = "zh-TW" if _TRADITIONAL.intersection(parts) else "zh-CN"
    return base if base in LANGUAGES else DEFAULT


def _of_windows() -> str:
    number = ctypes.WinDLL("kernel32").GetUserDefaultUILanguage()
    return locale.windows_locale.get(number, "")


def _of_macos() -> str:
    """An app started from the Finder has no locale in its environment."""
    try:
        listed = subprocess.run(
            ["/usr/bin/defaults", "read", "-g", "AppleLanguages"],
            capture_output=True,
            text=True,
            timeout=5,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    first = re.search(r"[A-Za-z]{2,3}(-[A-Za-z0-9]+)*", listed)
    return first.group() if first else ""


def system_language() -> str:
    """One of ``LANGUAGES``, or English."""
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if value := os.environ.get(name):
            return closest(value)
    if sys.platform == "win32":
        return closest(_of_windows())
    if sys.platform == "darwin":
        return closest(_of_macos())
    return DEFAULT


__all__ = ["DEFAULT", "LANGUAGES", "closest", "system_language"]
