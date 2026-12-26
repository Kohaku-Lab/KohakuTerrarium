"""feeds: the address of a channel, the release in it for this machine, the kept copy."""

import urllib.error

import pytest

from kohakuterrarium.launcher import feeds
from kohakuterrarium.launcher.feeds import FeedError, NotOfferedError, OtherPythonError
from kohakuterrarium.launcher.settings import AppSettings, FeedConfig

FEED = FeedConfig(kind="custom", url="https://m.example/kt/")
STABLE = "https://m.example/kt/stable.json"
HERE = {"platform_tag": "linux-x64", "py_abi_tag": "cp313"}


def _release(version: str, platform="linux-x64", abi="cp313") -> dict:
    artifact = {
        "platform": platform,
        "py_abi": abi,
        "url": f"https://example.test/{version}.tar.zst",
        "sha256": "f" * 64,
        "size_bytes": 12345,
    }
    return {"version": version, "build_id": "b", "artifacts": [artifact]}


MANIFEST = {
    "schema": 1,
    "channel": "stable",
    "releases": [
        _release("1.5.1"),
        _release("1.5.0"),
        _release("1.4.0", platform="win-x64"),
        _release("1.3.0", abi="cp312"),
    ],
}


@pytest.mark.parametrize(
    ("feed", "url"),
    [
        (
            FeedConfig(kind="github_releases", repo="a/b"),
            "https://github.com/a/b/releases/download/manifests-nightly/nightly.json",
        ),
        (FEED, "https://m.example/kt/nightly.json"),
    ],
    ids=["github", "custom"],
)
def test_a_channel_is_read_from_the_address_of_its_feed(cfg_home, web, feed, url):
    web.serve(url, MANIFEST | {"channel": "nightly"})
    settings = AppSettings(feed=feed, channel="nightly")
    target = feeds.resolve_feed(settings, **HERE)
    assert target.version == "1.5.1"
    assert target.url == "https://example.test/1.5.1.tar.zst"
    assert target.sha256 == "f" * 64


@pytest.mark.parametrize(
    ("pinned", "version"),
    [("1.5.0", "1.5.0"), ("9.9.9", None), ("1.4.0", None), ("1.3.0", None)],
    ids=["present", "absent", "other-platform", "other-python"],
)
def test_a_pinned_release_is_taken_or_the_reason_told(cfg_home, web, pinned, version):
    web.serve(STABLE, MANIFEST)
    settings = AppSettings(feed=FEED, pinned_version=pinned)
    if version is None:
        with pytest.raises(FeedError):
            feeds.resolve_feed(settings, **HERE)
    else:
        assert feeds.resolve_feed(settings, **HERE).version == version


@pytest.mark.parametrize(
    ("platform", "expected"),
    [
        ("linux-x64", "3.0.0"),
        ("macos-arm64", "2.9.0"),
        ("macos-x64", NotOfferedError),
        ("win-x64", OtherPythonError),
    ],
    ids=["all files", "its files come later", "no files", "a newer Python"],
)
def test_a_system_gets_the_newest_release_with_files_for_it(platform, expected):
    newest = _release("3.0.0")
    newest["artifacts"] += _release("3.0.0", "win-x64", "cp314")["artifacts"]
    older = _release("2.9.0")
    for one in ("macos-arm64", "win-x64"):
        older["artifacts"] += _release("2.9.0", one)["artifacts"]
    here = {"platform_tag": platform, "py_abi_tag": "cp313"}
    manifest = MANIFEST | {"releases": [newest, older]}
    if isinstance(expected, str):
        target = feeds.pick_target(manifest, AppSettings(), **here)
        assert (target.version, target.platform) == (expected, platform)
    else:
        with pytest.raises(expected) as told:
            feeds.pick_target(manifest, AppSettings(), **here)
        assert type(told.value) is expected


def test_only_releases_for_this_machine_are_listed():
    listed = feeds.list_available_releases(MANIFEST, **HERE)
    assert [release["version"] for release in listed] == ["1.5.1", "1.5.0"]


@pytest.mark.parametrize(
    "error",
    [
        urllib.error.URLError("no network"),
        urllib.error.HTTPError(STABLE, 503, "down", {}, None),
        urllib.error.HTTPError(STABLE, 304, "not modified", {}, None),
    ],
    ids=["offline", "server-error", "not-modified"],
)
def test_the_kept_manifest_serves_when_no_new_one_comes(cfg_home, web, error):
    settings = AppSettings(feed=FEED)
    web.fail(STABLE, error)
    with pytest.raises(FeedError):
        feeds.fetch_manifest(settings)
    web.serve(STABLE, MANIFEST)
    feeds.fetch_manifest(settings)
    web.fail(STABLE, error)
    assert feeds.fetch_manifest(settings) == MANIFEST


@pytest.mark.parametrize(
    ("body", "landed"),
    [
        (b"<html>", None),
        ({"schema": 2, "releases": []}, None),
        (MANIFEST, "http://m.example/kt/stable.json"),
    ],
    ids=["not-json", "other-schema", "redirect-to-plain-http"],
)
def test_a_manifest_that_cannot_be_used_is_not_kept(cfg_home, web, body, landed):
    settings = AppSettings(feed=FEED)
    web.serve(STABLE, body, landed=landed)
    with pytest.raises(FeedError):
        feeds.fetch_manifest(settings)
    web.fail(STABLE, urllib.error.URLError("no network"))
    with pytest.raises(FeedError):
        feeds.fetch_manifest(settings)
