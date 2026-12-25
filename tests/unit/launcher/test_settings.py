"""settings: what the launcher takes from ``app-settings.json``."""

import json

import pytest

from kohakuterrarium.launcher import settings
from kohakuterrarium.launcher.settings import (
    AppSettings,
    FeedConfig,
    RuntimeConfig,
    UpdateConfig,
)


def test_the_first_load_writes_the_defaults(cfg_home):
    loaded = settings.load()
    assert loaded == AppSettings()
    assert loaded.channel == "stable"
    assert loaded.update.mode == "notify-on-launch"
    assert (cfg_home / "app-settings.json").is_file()
    assert settings.load() == loaded


def test_every_setting_survives_the_file_and_the_api(cfg_home):
    original = AppSettings(
        feed=FeedConfig(kind="custom", repo="x/y", url="https://example.test"),
        channel="beta",
        pinned_version="1.5.0",
        update=UpdateConfig(
            mode="auto-on-launch", check_cache_hours=2, keep_versions=5
        ),
        runtime=RuntimeConfig("1.5.0", "b1", "2026-05-19T00:00:00+00:00", "offline"),
    )
    settings.save(original)
    assert settings.load() == original
    sent = json.loads(json.dumps(settings.to_public_dict(original)))
    assert settings.from_public_dict(sent) == original


@pytest.mark.parametrize("text", ["{not json", "[]"])
def test_a_damaged_file_gives_defaults_and_stays_as_it_is(cfg_home, text):
    path = cfg_home / "app-settings.json"
    path.write_text(text, encoding="utf-8")
    assert settings.load() == AppSettings()
    assert path.read_text(encoding="utf-8") == text


@pytest.mark.parametrize(
    ("written", "taken"),
    [
        ({"feed": {"kind": "custom"}}, AppSettings()),
        ({"feed": {"kind": "custom", "url": "http://plain.test"}}, AppSettings()),
        ({"feed": {"kind": "ftp", "url": "https://x.test"}}, AppSettings()),
        ({"channel": "experimental"}, AppSettings()),
        ({"pinned_version": " "}, AppSettings()),
        (
            {"update": {"mode": "manual", "keep-versions": -1, "check-cache-hours": 0}},
            AppSettings(update=UpdateConfig(mode="manual")),
        ),
        (
            {
                "source": {"kind": "git", "spec": "git+https://x"},
                "update": {"mode": "manual", "check-cache-hours": 8},
                "runtime": {"venv-path": "/old/path"},
            },
            AppSettings(update=UpdateConfig(mode="manual", check_cache_hours=8)),
        ),
    ],
    ids=[
        "custom-without-url",
        "plain-http",
        "feed-kind",
        "channel",
        "blank-pin",
        "numbers",
        "first-schema",
    ],
)
def test_a_value_that_cannot_be_used_becomes_its_default(cfg_home, written, taken):
    path = cfg_home / "app-settings.json"
    path.write_text(json.dumps(written), encoding="utf-8")
    assert settings.load() == taken
