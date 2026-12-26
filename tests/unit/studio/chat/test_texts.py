"""The language in which KT says sorry in a chat app."""

import pytest

from kohakuterrarium.studio.chat.texts import SORRY, language_of


@pytest.mark.parametrize(
    ("text", "setup", "expected"),
    [
        ("Are you there?", "zh-TW", "en"),
        ("Bist du da?", "de", "de"),
        ("你們還在嗎", "en", "zh-TW"),
        ("你们还在吗", "zh-TW", "zh-CN"),
        ("你好", "zh-TW", "zh-TW"),
        ("你好", "en", "zh-CN"),
        ("元気ですか", "en", "ja"),
        ("안녕", "", "ko"),
        ("👍", "ja", "ja"),
        ("👍", "", "en"),
        ("👍", "fr", "en"),
    ],
)
def test_the_language_of_a_text(text, setup, expected):
    assert language_of(text, setup) == expected
    assert expected in SORRY
