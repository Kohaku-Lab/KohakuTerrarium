"""Sentences in the language of the user: written in English where they are said."""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.utils.language import system_language

# the order of the translations of a sentence
LANGUAGES = ("zh-TW", "zh-CN", "ja", "ko", "de")
Table = dict[str, tuple[str, ...]]


def speaker(words: Table) -> Callable[..., str]:
    """Says sentences of ``words`` in the language of the user, filled in with values."""

    def say(text: str, /, **values: Any) -> str:
        language = system_language()
        if language in LANGUAGES and text in words:
            text = words[text][LANGUAGES.index(language)]
        return text.format(**values) if values else text

    return say


__all__ = ["LANGUAGES", "Table", "speaker"]
