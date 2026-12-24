"""The sentences of the launcher: every one in every language."""

import string

import pytest

from kohakuterrarium.launcher.trouble import language, words


def _fields(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


@pytest.mark.parametrize("sentence", words.WORDS)
def test_every_translation_says_the_same_values(sentence):
    """A missing translation or a wrong name in one raises where KT cannot start."""
    translations = words.WORDS[sentence]
    assert len(translations) == len(language.TRANSLATED)
    assert all(_fields(text) == _fields(sentence) for text in translations)
