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
from kohakuterrarium.launcher.outside.told import Way
from kohakuterrarium.llm.discovery.discovery import ModelDiscoveryError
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


def _status(code: int, text: str = "x", page: str = "") -> Exception:
    request = httpx.Request("POST", "https://api.example/v1")
    told = {"text": page} if page else {"json": {"error": {"message": text}}}
    response = httpx.Response(code, request=request, **told)
    return openai.APIStatusError(text, response=response, body=None)


def _caused(cause: Exception) -> Exception:
    request = httpx.Request("POST", "https://api.example/v1")
    error = openai.APIConnectionError(request=request)
    error.__cause__ = cause
    return error


def _stated(kind: str, **more: str) -> Exception:
    """An error of a package that says itself what it is, as KT wraps it."""
    error = RuntimeError("the package failed")
    error.refusal = {"kind": kind, **more}
    wrapped = ModelDiscoveryError("The package could not read its model list.")
    wrapped.__cause__ = error
    return wrapped


def _on_the_way(kind: str) -> ModelDiscoveryError:
    """As the shared client marks what stood between it and the provider."""
    error = httpx.ProxyError("refused")
    error.way = Way(kind, "api.openai.com", "proxy.local:3128")
    return _caused(error)


FAILURES = {
    "signed_out": (_stated("sign_in", command="claude auth login"), {}),
    "program_failed": (_stated("program", note="too old"), {"provider": "agy"}),
    "limit_used": (_status(429, "usage_limit_reached"), {}),
    "key_rejected": (_status(401, f"Incorrect API key provided: {KEY}"), {}),
    "sign_in_expired": (_status(401), {"signed_in": True}),
    "no_credit": (_status(400, "Your credit balance is too low"), {}),
    "rate_limited": (_status(429), {}),
    "unreachable": (_caused(httpx.ConnectError("getaddrinfo failed")), {}),
    "tls": (_caused(httpx.ConnectError("CERTIFICATE_VERIFY_FAILED certificate")), {}),
    "proxy_sign_in": (_on_the_way("proxy_sign_in"), {}),
    "proxy_refused": (_on_the_way("proxy"), {}),
    "not_allowed": (_on_the_way("not_allowed"), {}),
    "server_down": (
        _caused(httpx.ConnectError("refused")),
        {"base_url": "http://127.0.0.1:1/v1"},
    ),
    "model_unavailable": (_status(404), {"model": "m"}),
    "key_limited": (_status(403), {}),
    "no_access": (_status(403), {"provider": "codex", "signed_in": True}),
    "kept_out": (_status(403, page="<!DOCTYPE html><title>x</title>"), {}),
    "no_https": (_caused(httpx.ConnectError("[SSL: WRONG_VERSION_NUMBER] x")), {}),
    "region": (_status(403, "unsupported_country_region_territory"), {}),
    "service_down": (_status(503), {}),
    "no_answer": (TimeoutError(), {"model": "m"}),
    "no_text": (UnusableResponseError("none", reason="empty"), {"model": "m"}),
    "config_damaged": (ConfigError("bad yaml"), {}),
    "refused": (_status(418), {}),
    "unknown": (RuntimeError("odd"), {}),
}


@pytest.mark.parametrize("expected", FAILURES)
def test_a_failure_becomes_a_problem_with_a_cause_and_a_way_out(expected, monkeypatch):
    monkeypatch.setattr(problems, "known_proxy", lambda url: "")
    error, context = FAILURES[expected]
    context = {"provider": "openai", **context}
    found = problems.explain(error, secrets=(KEY,), **context)
    assert found.id == expected
    for lang in LANGS:
        view = found.view(lang)
        assert view["title"]["text"] and view["cause"]["text"]
        assert view["actions"] and all(entry["label"] for entry in view["actions"])
        assert "{" not in view["title"]["text"] + view["cause"]["text"]
    assert KEY not in str(view)


@pytest.mark.parametrize(
    "kind, found", [("credit", "no_credit"), ("model", "model_unavailable")]
)
def test_a_package_is_believed_about_its_own_error(kind, found):
    view = problems.explain(_stated(kind), provider="claude-code", model="m").view("en")
    assert view["id"] == found
    urls = [entry["url"] for entry in view["actions"] if "url" in entry]
    assert urls == (["https://claude.ai/settings/billing"] if kind == "credit" else [])


def test_a_proxy_is_named_without_its_password(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://me:pw@proxy.local:3128")
    error, _ = FAILURES["unreachable"]
    view = problems.explain(error, provider="openai").view("en")
    assert "proxy.local:3128" in view["cause"]["text"]
    assert "pw" not in str(view)


def test_not_configured_means_the_login_is_missing():
    error = LLMNotConfiguredError("nobody is signed in")
    assert problems.explain(error, provider="codex", signed_in=True).id == (
        "sign_in_expired"
    )
