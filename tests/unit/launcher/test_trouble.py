"""The sentences of the launcher: every one in every language, in the one KT would take."""

import string

import pytest

from kohakuterrarium.launcher.trouble import language, words
from kohakuterrarium.utils import language as of_kt


def _fields(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


@pytest.mark.parametrize("sentence", words.WORDS)
def test_every_translation_says_the_same_values(sentence):
    """A missing translation or a wrong name in one raises where KT cannot start."""
    translations = words.WORDS[sentence]
    assert len(translations) == len(language.LANGUAGES)
    assert all(_fields(text) == _fields(sentence) for text in translations)


@pytest.mark.parametrize(
    "tag",
    "zh_TW.UTF-8 zh-Hant-HK zh_CN zh-Hans zh ja_JP ko-KR de_AT.UTF-8@euro fr_FR C "
    "C.UTF-8 en_US".split(),
)
def test_the_launcher_and_kt_take_the_same_language(tag):
    assert language.closest(tag) == of_kt.closest(tag)
