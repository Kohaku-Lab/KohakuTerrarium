"""Every sentence exists in every language, and every problem has a way out."""

import re
import string

import httpx
import openai
import pytest

from kohakuterrarium.errors import (
    ConfigError,
    LLMNotConfiguredError,
    UnusableResponseError,
)
from kohakuterrarium.studio.setup import problems, texts

LANGS = ("en", "zh-CN", "zh-TW", "ja", "ko", "de")
KEY = "sk-proj-canary-0123456789"


def _fields(sentence: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(sentence) if name}


def test_the_languages_have_the_same_keys_and_the_same_values():
    assert sorted(texts.LANGUAGES) == sorted(LANGS)
    english = texts.LANGUAGES["en"]
    for lang, other in texts.LANGUAGES.items():
        assert other.keys() == english.keys()
        for key, sentence in english.items():
            assert _fields(other[key]) == _fields(sentence), (lang, key)
            commands = re.findall(r"`[^`]+`|--[a-z-]+|\b[A-Z]+(?:_[A-Z]+)+\b", sentence)
            assert all(command in other[key] for command in commands), (lang, key)


@pytest.mark.parametrize(
    ("asked", "used"),
    [
        ("zh-Hant-HK", "zh-TW"),
        ("zh_CN.UTF-8", "zh-CN"),
        ("zh", "zh-CN"),
        ("ja_JP.UTF-8", "ja"),
        ("Korean_Korea", "ko"),
        ("German_Germany", "de"),
        ("de-AT", "de"),
        ("den", "en"),
        ("fr", "en"),
        ("", "en"),
    ],
)
def test_a_locale_picks_the_nearest_language(asked, used):
    assert texts.language(asked) == used


def _status(code: int, text: str = "x") -> Exception:
    request = httpx.Request("POST", "https://api.example/v1")
    response = httpx.Response(code, request=request, json={"error": {"message": text}})
    return openai.APIStatusError(text, response=response, body=None)


def _caused(cause: Exception) -> Exception:
    request = httpx.Request("POST", "https://api.example/v1")
    error = openai.APIConnectionError(request=request)
    error.__cause__ = cause
    return error


FAILURES = {
    "key_rejected": (_status(401, f"Incorrect API key provided: {KEY}"), {}),
    "sign_in_expired": (_status(401), {"signed_in": True}),
    "no_credit": (_status(400, "Your credit balance is too low"), {}),
    "rate_limited": (_status(429), {}),
    "unreachable": (_caused(httpx.ConnectError("getaddrinfo failed")), {}),
    "tls": (_caused(httpx.ConnectError("CERTIFICATE_VERIFY_FAILED certificate")), {}),
    "server_down": (
        _caused(httpx.ConnectError("refused")),
        {"base_url": "http://127.0.0.1:1/v1"},
    ),
    "model_unavailable": (_status(404), {"model": "m"}),
    "region": (_status(403, "unsupported_country_region_territory"), {}),
    "service_down": (_status(503), {}),
    "no_answer": (TimeoutError(), {"model": "m"}),
    "no_text": (UnusableResponseError("none", reason="empty"), {"model": "m"}),
    "config_damaged": (ConfigError("bad yaml"), {}),
    "unknown": (_status(418), {}),
}


@pytest.mark.parametrize("expected", FAILURES)
def test_a_failure_becomes_a_problem_with_a_cause_and_a_way_out(expected, monkeypatch):
    monkeypatch.setattr(problems, "getproxies", dict)
    error, context = FAILURES[expected]
    found = problems.explain(error, provider="openai", secrets=(KEY,), **context)
    assert found.id == expected
    for lang in LANGS:
        view = found.view(lang)
        assert view["title"]["text"] and view["cause"]["text"]
        assert view["actions"] and all(entry["label"] for entry in view["actions"])
        assert "{" not in view["title"]["text"] + view["cause"]["text"]
    assert KEY not in str(view)


def test_a_proxy_is_named_without_its_password(monkeypatch):
    monkeypatch.setattr(
        problems, "getproxies", lambda: {"https": "http://me:pw@proxy.local:3128"}
    )
    error, _ = FAILURES["unreachable"]
    view = problems.explain(error, provider="openai").view("en")
    assert "proxy.local:3128" in view["cause"]["text"]
    assert "pw" not in str(view)


def test_not_configured_means_the_login_is_missing():
    error = LLMNotConfiguredError("nobody is signed in")
    assert problems.explain(error, provider="codex", signed_in=True).id == (
        "sign_in_expired"
    )
