"""The language this system shows to its user: the rule of ``utils/wording/language.py``."""

import ctypes
import locale
import os
import re
import subprocess
import sys
from functools import lru_cache

DEFAULT = "en"
# The order of the translations of a sentence.
TRANSLATED = ("zh-TW", "zh-CN", "ja", "ko", "de")
LANGUAGES = (DEFAULT, *TRANSLATED)

_TRADITIONAL = {"tw", "hk", "mo", "hant"}
# Windows names a region's language in words.
_NAMES = {"chinese": "zh", "japanese": "ja", "german": "de", "korean": "ko"}


def _known(name: str | None) -> str | None:
    """The one of ``LANGUAGES`` a system means by ``name``."""
    tag = (name or "").lower()
    parts = re.split(r"[-_.@]", tag)
    first = parts[0].split("(")[0].strip()
    base = _NAMES.get(first, first)
    if base == "zh":
        traditional = "traditional" in tag or _TRADITIONAL.intersection(parts)
        base = "zh-TW" if traditional else "zh-CN"
    return base if base in LANGUAGES else None


def closest(name: str | None) -> str:
    """The language for a tag such as ``zh_TW.UTF-8`` or ``ja-JP``, else English."""
    return _known(name) or DEFAULT


@lru_cache(maxsize=1)
def _display_language() -> str:
    """The language Windows or macOS shows its menus in."""
    if sys.platform == "win32":
        number = ctypes.WinDLL("kernel32").GetUserDefaultUILanguage()
        return locale.windows_locale.get(number, "")
    if sys.platform != "darwin":
        return ""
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
    """The environment's language, else the display's, else the region's, else English."""
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if value := os.environ.get(name):
            return closest(value)
    region = locale.getlocale()[0]
    return _known(_display_language()) or _known(region) or DEFAULT


__all__ = ["DEFAULT", "LANGUAGES", "TRANSLATED", "closest", "system_language"]
