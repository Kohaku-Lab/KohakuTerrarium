"""The language of a reader, by the one rule KT and its launcher each have a copy of."""

import ctypes
import locale
import runpy
import subprocess
import sys
from types import SimpleNamespace

import pytest

from kohakuterrarium.launcher.trouble import language as of_launcher
from kohakuterrarium.utils.wording import language


@pytest.fixture(params=[language, of_launcher], ids=["kt", "launcher"])
def copy(request):
    return request.param


@pytest.mark.parametrize(
    "name, expected",
    [
        ("zh_TW.UTF-8", "zh-TW"),
        ("zh-Hant-HK", "zh-TW"),
        ("Chinese (Traditional)_Taiwan", "zh-TW"),
        ("zh_CN", "zh-CN"),
        ("Chinese (Simplified)_China.936", "zh-CN"),
        ("zh", "zh-CN"),
        ("Japanese_Japan.932", "ja"),
        ("ja-JP", "ja"),
        ("German_Germany", "de"),
        ("de_AT.UTF-8", "de"),
        ("Korean_Korea", "ko"),
        ("en_US.UTF-8", "en"),
        ("C", "en"),
        ("fr_FR", "en"),
        ("", "en"),
        (None, "en"),
    ],
)
def test_closest(copy, name, expected):
    assert copy.closest(name) == expected


def test_only_what_is_offered_is_chosen():
    assert language.closest("ja", ("en", "zh-TW")) == "en"


def _computer(monkeypatch, system, environment, display, region):
    """This process on a computer with these settings."""
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(name, raising=False)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(locale, "getlocale", lambda: (region, None))
    if system == "win32":
        kernel = SimpleNamespace(GetUserDefaultUILanguage=lambda: display)
        monkeypatch.setattr(ctypes, "WinDLL", lambda _: kernel, raising=False)
    listed = SimpleNamespace(stdout=display)
    monkeypatch.setattr(subprocess, "run", lambda *_, **__: listed)
    monkeypatch.setattr(sys, "platform", system)


@pytest.mark.parametrize(
    "system, environment, display, region, expected",
    [
        ("win32", {}, 0x0404, "English_United States", "zh-TW"),
        ("win32", {}, 0x0409, "Chinese (Traditional)_Taiwan", "en"),
        ("win32", {}, 0x040C, "German_Germany", "de"),
        ("win32", {}, 0x040C, "French_France", "en"),
        ("win32", {"LANG": "ja_JP.UTF-8"}, 0x0404, "German_Germany", "ja"),
        ("win32", {"LANG": "fr_FR.UTF-8"}, 0x0404, "German_Germany", "en"),
        ("darwin", {}, '(\n    "zh-Hant-TW",\n    "en-TW"\n)\n', None, "zh-TW"),
        ("darwin", {}, '(\n    "fr-FR"\n)\n', "ko_KR", "ko"),
        ("darwin", {}, "", None, "en"),
        ("linux", {}, "", "de_DE", "de"),
        ("linux", {}, "", None, "en"),
        ("linux", {"LC_ALL": "ko_KR", "LANG": "de_DE"}, "", "ja_JP", "ko"),
        ("linux", {"LC_ALL": "", "LC_MESSAGES": "ja_JP"}, "", "de_DE", "ja"),
    ],
)
def test_environment_then_display_then_region(
    monkeypatch, copy, system, environment, display, region, expected
):
    of_a_new_process = runpy.run_path(copy.__file__)["system_language"]
    _computer(monkeypatch, system, environment, display, region)
    assert of_a_new_process() == expected


def test_the_chosen_language_comes_first(monkeypatch):
    _computer(monkeypatch, "linux", {"LC_ALL": "ko_KR"}, "", None)
    language.prefer("ja")
    try:
        assert language.system_language() == "ja"
    finally:
        language.prefer(None)
    assert language.system_language() == "ko"
