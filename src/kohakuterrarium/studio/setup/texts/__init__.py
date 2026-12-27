"""The words of setup in every language, addressed by one set of keys."""

from typing import Any

from kohakuterrarium.llm.profiles import companies
from kohakuterrarium.llm.sign_in.words import WORDS
from kohakuterrarium.studio.setup.texts import de, en, ja, ko, zh_cn, zh_tw
from kohakuterrarium.utils.wording.language import closest, system_language

# The values of a sentence that may be the name of a company.
_NAMED = ("name", "provider")

LANGUAGES: dict[str, dict[str, str]] = {
    "en": en.TEXTS,
    "zh-CN": zh_cn.TEXTS,
    "zh-TW": zh_tw.TEXTS,
    "ja": ja.TEXTS,
    "ko": ko.TEXTS,
    "de": de.TEXTS,
}
# Why a sign-in failed is said in the words that its page in the browser has.
for _lang, _texts in LANGUAGES.items():
    for _key, _words in WORDS[_lang].items():
        if _key.startswith("cause."):
            _name = f"problem.sign_in_failed.{_key.replace('.', '_')}"
            _texts[_name] = _words.replace("{service}", "{provider}")


def language(name: str | None) -> str:
    """The closest language setup has for a tag such as ``zh_TW.UTF-8``."""
    return closest(name, LANGUAGES)


def text(key: str, lang: str = "en", **values: Any) -> str:
    """The text of ``key``, filled in; a company has the name people know in ``lang``."""
    lang = language(lang)
    names = {
        key: companies.name_in(value, lang)
        for key, value in values.items()
        if key in _NAMED and isinstance(value, str)
    }
    return LANGUAGES[lang][key].format(**{**values, **names})


def message(key: str, lang: str = "en", **values: Any) -> dict[str, Any]:
    """The text of ``key`` together with its key and values."""
    return {"key": key, "values": values, "text": text(key, lang, **values)}


__all__ = ["LANGUAGES", "language", "message", "system_language", "text"]
