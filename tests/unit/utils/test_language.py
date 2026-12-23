"""The language of a reader from the names systems give it."""

import pytest

from kohakuterrarium.utils import language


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
def test_closest(name, expected):
    assert language.closest(name) == expected


def test_only_what_is_offered_is_chosen():
    assert language.closest("ja", ("en", "zh-TW")) == "en"


def test_the_environment_decides_before_the_system(monkeypatch):
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(
        language.locale, "getlocale", lambda: ("German_Germany", "1252")
    )
    assert language.system_language() == "de"
    monkeypatch.setenv("LANG", "ko_KR.UTF-8")
    assert language.system_language() == "ko"
    monkeypatch.setenv("LC_ALL", "ja_JP.UTF-8")
    assert language.system_language() == "ja"
