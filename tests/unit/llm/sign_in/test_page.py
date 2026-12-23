"""The page at the end of a sign-in: languages, words and what it may contain."""

import base64
import hashlib
import re

import pytest

from kohakuterrarium.llm.sign_in import page
from kohakuterrarium.llm.sign_in.failure import DETAIL_LIMIT, SignInFailed
from kohakuterrarium.llm.sign_in.words import WORDS, language


@pytest.mark.parametrize(
    "accepted, expected",
    [
        ("", "en"),
        ("fr-FR,fr;q=0.9", "en"),
        ("fr,de;q=0.7,en;q=0.5", "de"),
        ("zh-TW,zh;q=0.9,en;q=0.8", "zh-TW"),
        ("zh-Hant-HK", "zh-TW"),
        ("zh", "zh-CN"),
        ("zh-Hans-CN;q=1", "zh-CN"),
        ("JA", "ja"),
        ("ko-KR", "ko"),
    ],
)
def test_the_language_is_the_first_one_the_page_has(accepted, expected):
    assert language(accepted) == expected


def test_every_language_says_everything():
    for lang, words in WORDS.items():
        assert words.keys() == WORDS["en"].keys(), lang
        for key, text in words.items():
            assert ("{service}" in text) == ("{service}" in WORDS["en"][key]), (
                lang,
                key,
            )


@pytest.mark.parametrize("lang", WORDS)
def test_success_failure_and_an_old_page_are_told_apart(lang):
    words = WORDS[lang]
    error = SignInFailed("denied", "access_denied", service="ChatGPT")
    pages = {
        "done": page.done("ChatGPT", lang),
        "failed": page.failed("ChatGPT", lang, error),
        "stale": page.stale("ChatGPT", lang),
    }
    for state, html in pages.items():
        assert f'<html lang="{lang}">' in html and f'<main class="{state}">' in html
        said = [name for name in pages if f"<h1>{words[f'{name}.title']}</h1>" in html]
        assert said == [state]
        assert words["close"] in html and "$" not in html
    assert "<code>access_denied</code>" in pages["failed"]


def test_the_page_brings_everything_along_and_runs_only_its_own_script():
    html = page.done("ChatGPT", "en")
    assert not re.search(r"https?://|url\(|@import|<link|src=", html)
    script = re.search(r"<script>(.*?)</script>", html)[1]
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"'sha256-{digest}'" in page.HEADERS["Content-Security-Policy"]


def test_what_the_service_said_is_shown_as_text_and_cut():
    error = SignInFailed("refused", "<script>x</script> " + "a" * 900, service="S")
    html = page.failed("S", "en", error)
    assert "<script>x" not in html and "&lt;script&gt;x" in html
    assert "a" * DETAIL_LIMIT not in html


def test_an_unknown_error_is_not_shown_in_the_browser():
    html = page.failed("S", "en", RuntimeError("internal words"))
    assert "internal words" not in html
    assert WORDS["en"]["cause.other"] in html
