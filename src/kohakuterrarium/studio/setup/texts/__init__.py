"""The words of setup in every language, addressed by one set of keys."""

import locale
import os
from typing import Any

from kohakuterrarium.studio.setup.texts import de, en, ja, ko, zh_cn, zh_tw

LANGUAGES: dict[str, dict[str, str]] = {
    "en": en.TEXTS,
    "zh-CN": zh_cn.TEXTS,
    "zh-TW": zh_tw.TEXTS,
    "ja": ja.TEXTS,
    "ko": ko.TEXTS,
    "de": de.TEXTS,
}

_TRADITIONAL = ("tw", "hk", "mo", "hant")
# Windows names the language of a computer in words.
_NAMES = {"japanese": "ja", "korean": "ko", "german": "de"}


def language(name: str | None) -> str:
    """The closest language setup has for a tag such as ``zh_TW.UTF-8``."""
    tag = (name or "").replace("_", "-").split(".")[0].lower()
    if tag.startswith(("zh", "chinese")):
        traditional = any(part in _TRADITIONAL for part in tag.split("-"))
        return "zh-TW" if traditional or "traditional" in tag else "zh-CN"
    first = tag.split("-")[0]
    found = _NAMES.get(first, first)
    return found if found in LANGUAGES else "en"


def system_language() -> str:
    """The language of this computer's user."""
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if value := os.environ.get(name):
            return language(value)
    return language(locale.getlocale()[0])


def text(key: str, lang: str = "en", **values: Any) -> str:
    """The text of ``key``, filled in."""
    return LANGUAGES[language(lang)][key].format(**values)


def message(key: str, lang: str = "en", **values: Any) -> dict[str, Any]:
    """The text of ``key`` together with its key and values."""
    return {"key": key, "values": values, "text": text(key, lang, **values)}


__all__ = ["LANGUAGES", "language", "message", "system_language", "text"]
