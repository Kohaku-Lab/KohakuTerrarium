"""What the built-in slash commands say, in the language of who typed them.

A sentence is written in English where a command says it, and that sentence is
its key here. One without a translation is said in English.
"""

from typing import Any

from kohakuterrarium.builtins.command_words import (
    away,
    budding,
    de,
    editing,
    ja,
    keys,
    ko,
    origins,
    pictures,
    refused,
    stopped,
    zh_cn,
    zh_tw,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.wording.language import DEFAULT, closest

cell_len = deferred("rich.cells:cell_len")


def _of_all(nth: int) -> dict[str, str]:
    """The tables that hold every language, in the ``nth`` one."""
    tables = refused, stopped, editing, origins, budding, away, pictures, keys
    return {e: said for table in tables for e, said in table.words(nth).items()}


WORDS: dict[str, dict[str, str]] = {
    "zh-TW": zh_tw.WORDS | _of_all(0),
    "zh-CN": zh_cn.WORDS | _of_all(1),
    "ja": ja.WORDS | _of_all(2),
    "de": de.WORDS | _of_all(4),
    "ko": ko.WORDS | _of_all(3),
}


class Say:
    """Says sentences in one language, filled in with values."""

    def __init__(self, language: str | None = DEFAULT) -> None:
        self.language = closest(language)
        self._words = WORDS.get(self.language, {})

    @classmethod
    def to(cls, context: Any) -> "Say":
        """In the language of who typed the command of ``context``."""
        return cls(getattr(context, "language", DEFAULT))

    def __call__(self, sentence: str, /, **values: Any) -> str:
        text = self._words.get(sentence, sentence)
        return text.format(**values) if values else text

    def many(self, n: int, one: str, more: str, /, **values: Any) -> str:
        """``one`` or ``more``, whichever fits the number ``{n}``."""
        return self(one if n == 1 else more, n=n, **values)

    def messages(self, n: int) -> str:
        """``3 messages``."""
        return self.many(n, "{n} message", "{n} messages")

    def enabled(self, on: bool) -> str:
        """``enabled`` or ``disabled``, both of one width for a list."""
        words = self("enabled"), self("disabled")
        width = max(cell_len(word) for word in words)
        word = words[0 if on else 1]
        return " " * (width - cell_len(word)) + word

    def usage(self, line: str) -> str:
        """How a command is written."""
        return self("Usage: {line}", line=line)


def translations(sentence: str) -> dict[str, str]:
    """``sentence`` in every language that has it."""
    return {name: words[sentence] for name, words in WORDS.items() if sentence in words}


ENGLISH = Say()

__all__ = ["ENGLISH", "WORDS", "Say", "translations"]
