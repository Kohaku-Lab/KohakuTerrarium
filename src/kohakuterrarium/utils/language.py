"""Which language a person reads, as the tags of the web page: ``zh-TW``, ``de``."""

import ctypes
import locale
import os
import re
import subprocess
import sys
from collections.abc import Collection
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

DEFAULT = "en"
# Those of the web page.
LANGUAGES = ("en", "zh-TW", "zh-CN", "ja", "de", "ko")

_TRADITIONAL = {"tw", "hk", "mo", "hant"}
# Windows names a region's language in words.
_NAMES = {"chinese": "zh", "japanese": "ja", "german": "de", "korean": "ko"}


@dataclass
class _Chosen:
    name: str | None = None


_chosen = _Chosen()


@lru_cache(maxsize=256)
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


def closest(name: str | None, offered: Collection[str] = LANGUAGES) -> str:
    """The one of ``offered`` for a tag such as ``zh_TW.UTF-8``, else English."""
    known = _known(name)
    return known if known in offered else DEFAULT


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


def _of_computer() -> str:
    """The environment's language, else the display's, else the region's, else English."""
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if value := os.environ.get(name):
            return closest(value)
    shown = _known(_display_language())
    return shown or _known(locale.getlocale()[0]) or DEFAULT


def prefer(name: str | None) -> None:
    """Say everything of this process in ``name``; nothing: in the computer's language."""
    _chosen.name = name if name in LANGUAGES else None


def system_language() -> str:
    """The language for what is said in a terminal: the chosen one, else the computer's."""
    return _chosen.name or _of_computer()


def other_languages(entry: Any) -> dict[str, str]:
    """What the ``description_i18n`` of ``entry`` says, by language; malformed parts are left out."""
    raw = entry.get("description_i18n") if isinstance(entry, dict) else None
    if not isinstance(raw, dict):
        return {}
    pairs = [(k.strip(), v.strip()) for k, v in raw.items() if _are_texts(k, v)]
    return {language: text for language, text in pairs if language and text}


def with_words(
    schema: dict[str, Any], words: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """The options of ``schema``, each with what ``words`` says of it in other languages
    as ``i18n``."""
    return {
        option: {**(spec or {}), "i18n": words[option]} if option in words else spec
        for option, spec in schema.items()
    }


def _are_texts(*values: Any) -> bool:
    return all(isinstance(value, str) for value in values)


def english(sentence: str, /, **values: Any) -> str:
    """``sentence`` as it is written, filled in with ``values``: says it untranslated."""
    return sentence.format(**values) if values else sentence
