"""Which language a person reads, as the tags of the web page: ``zh-TW``, ``de``."""

import locale
import os
from collections.abc import Collection

DEFAULT = "en"
# Those of the web page.
LANGUAGES = ("en", "zh-TW", "zh-CN", "ja", "de", "ko")

_TRADITIONAL = ("tw", "hk", "mo", "hant")
# Windows names a locale in words.
_NAMES = {"chinese": "zh", "japanese": "ja", "german": "de", "korean": "ko"}


def closest(name: str | None, offered: Collection[str] = LANGUAGES) -> str:
    """The one of ``offered`` for a tag such as ``zh_TW.UTF-8``, else English."""
    tag = (name or "").replace("_", "-").split(".")[0].lower()
    first = tag.split("-")[0].split("(")[0].strip()
    base = _NAMES.get(first, first)
    if base == "zh":
        traditional = any(part in _TRADITIONAL for part in tag.split("-"))
        base = "zh-TW" if traditional or "traditional" in tag else "zh-CN"
    return base if base in offered else DEFAULT


def system_locale() -> str | None:
    """The name this computer has for the language of its user."""
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if value := os.environ.get(name):
            return value
    return locale.getlocale()[0]


def system_language() -> str:
    """The language of this computer, for what is said in a terminal."""
    return closest(system_locale())
