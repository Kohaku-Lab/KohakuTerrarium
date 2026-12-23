"""The words of setup in every language, addressed by one set of keys."""

from typing import Any

from kohakuterrarium.studio.setup.texts import de, en, ja, ko, zh_cn, zh_tw
from kohakuterrarium.utils.language import closest, system_locale

LANGUAGES: dict[str, dict[str, str]] = {
    "en": en.TEXTS,
    "zh-CN": zh_cn.TEXTS,
    "zh-TW": zh_tw.TEXTS,
    "ja": ja.TEXTS,
    "ko": ko.TEXTS,
    "de": de.TEXTS,
}


def language(name: str | None) -> str:
    """The closest language setup has for a tag such as ``zh_TW.UTF-8``."""
    return closest(name, LANGUAGES)


def system_language() -> str:
    """The language of this computer's user."""
    return language(system_locale())


def text(key: str, lang: str = "en", **values: Any) -> str:
    """The text of ``key``, filled in."""
    return LANGUAGES[language(lang)][key].format(**values)


def message(key: str, lang: str = "en", **values: Any) -> dict[str, Any]:
    """The text of ``key`` together with its key and values."""
    return {"key": key, "values": values, "text": text(key, lang, **values)}


__all__ = ["LANGUAGES", "language", "message", "system_language", "text"]
