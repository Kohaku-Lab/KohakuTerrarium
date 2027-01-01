"""update_runner: which release becomes the active one, from the shell and from the feed."""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from kohakuterrarium.launcher import (
    bootloader,
    feeds,
    newer,
    paths,
    settings,
    tree_ops,
    update_runner,
)
from kohakuterrarium.launcher.trouble import words
from tests.unit.launcher.conftest import release_members, write_archive

LISTS = (
    f"https://github.com/{settings.DEFAULT_REPO}/releases/download/"
    "manifests-{0}/{0}.json"
)
STABLE = LISTS.format("stable")


@pytest.fixture
def feed(cfg_home, web, tmp_path):
    """Publish a release on a channel."""

    def publish(
        version: str, *, members=None, body=None, sha256=None, channel="stable"
    ) -> None:
        archive = tmp_path / f"{version}.tar.gz"
        write_archive(archive, members or release_members(version))
        whole = archive.read_bytes()
        url = f"https://example.test/{version}.tar.gz"
        artifact = {
            "platform": feeds.current_platform_tag(),
            "py_abi": feeds.current_py_abi_tag(),
            "url": url,
            "sha256": sha256 or hashlib.sha256(body or whole).hexdigest(),
        }
        release = {"version": version, "build_id": "feed", "artifacts": [artifact]}
        whole_list = {"schema": 1, "channel": channel, "releases": [release]}
        web.serve(LISTS.format(channel), whole_list)
        web.serve(url, body or whole)

    return publish


def _activate(version: str) -> None:
    paths.site_packages_dir(paths.version_dir(version)).mkdir(parents=True)
    tree_ops.write_active_pointer(version, build_id="before")


def _active() -> str | None:
    pointer = tree_ops.read_active_pointer()
    return pointer.version if pointer else None


def _on_disk() -> set[str]:
    return {entry.name for entry in paths.versions_dir().iterdir()}


def test_first_install_takes_the_feed_when_the_shipped_release_is_broken(ship, feed):
    ship("9.9.9", broken=True)
    feed("2.0.0")
    result = update_runner.first_install()
    assert result.ok and result.version == "2.0.0"
    assert _active() == "2.0.0" and _on_disk() == {"2.0.0"}


def test_the_newest_shipped_archive_counts_and_its_manifest_file_does_not(ship):
    archive = ship("2.2.2.dev20261107")
    archive.with_name("kohakuterrarium-3.0.0-win-x64.tar.zst.manifest.json").touch()
    assert update_runner.bundled_version() == "2.2.2.dev20261107"
    ship("2.2.5")
    ship("2.2.5rc1")
    assert update_runner.bundled_version() == "2.2.5"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows keeps what is in use")
@pytest.mark.parametrize("use", ["runs", "open"])
def test_a_repair_replaces_what_runs_and_leaves_what_is_held_open(
    feed, monkeypatch, use
):
    """What the person then does is ``kt serve stop``, which needs a release to start."""
    monkeypatch.setattr(tree_ops, "HELD_SECONDS", 0)
    _activate("2.0.0")
    program = paths.version_dir("2.0.0") / "used.exe"
    shutil.copy(Path(os.environ["SystemRoot"]) / "System32/more.com", program)
    feed("2.0.0")
    with subprocess.Popen([program], stdin=subprocess.PIPE) as running:
        held = program.with_name("held.txt").open("w") if use == "open" else None
        result = update_runner.reset()
        assert running.poll() is None and _active() == "2.0.0"
        assert program.exists() is bool(held)
        if held:
            held.close()
            assert result.trouble == words.HELD
            result = update_runner.reset()
        assert result.ok and not program.exists()
        running.kill()


@pytest.mark.parametrize(
    ("active", "offered", "pinned", "after"),
    [
        ("2.2.1.dev11", "2.2.1.dev20261031", None, "2.2.1.dev20261031"),
        ("1.5.1", "1.5.1", None, "1.5.1"),
        ("2.2.1.dev20261031", "2.2.0", None, "2.2.1.dev20261031"),
        ("2.2.1.dev20261031", "2.2.0", "2.2.0", "2.2.0"),
    ],
    ids=["newer", "same", "older", "older-but-pinned"],
)
def test_an_update_goes_backwards_only_to_a_pinned_version(
    feed, active, offered, pinned, after
):
    _activate(active)
    settings.save(settings.AppSettings(pinned_version=pinned))
    feed(offered)

    asked = update_runner.probe_only()
    result = update_runner.run_update()

    # an older one of a list that lags is not told as newer, nor as the newest
    for told in (asked, result):
        assert told.ok and told.version == after
        assert told.skipped_reason == (None if after != active else "up-to-date")
    assert result.restart_required is (after != active)
    assert _active() == after
    assert _on_disk() == {active, after}


@pytest.mark.parametrize("by", ["shipped", "one-line"])
def test_a_candidate_gets_the_next_one_then_its_release_and_is_on_stable_again(
    ship, feed, by
):
    feed("2.2.7")
    feed("3.0.0rc1", channel="beta")
    if by == "shipped":
        ship("3.0.0rc1")
        bootloader.prepare([])
    else:
        bootloader.prepare(["--install", "--channel", "beta"])
    assert _active() == "3.0.0rc1" and settings.load().channel == "stable"

    for version in ("3.0.0rc2", "3.0.0"):
        feed(version, channel="beta")
        assert update_runner.run_update().version == version == _active()
    # The next candidate is not for someone who has a release.
    feed("3.0.0")
    feed("3.1.0rc1", channel="beta")
    assert update_runner.run_update().skipped_reason == "up-to-date"
    assert _active() == "3.0.0"


@pytest.mark.parametrize(
    "offer",
    [
        {"sha256": "0" * 64},
        {"body": b"\x1f\x8b not an archive"},
        {"members": {"../../outside": "x"}},
        {"members": {"manifest.json": "{}"}},
    ],
    ids=["checksum", "damaged", "escaping", "incomplete"],
)
def test_a_release_that_is_not_whole_leaves_the_active_one(feed, tmp_path, offer):
    _activate("1.0.0")
    feed("2.0.0", **offer)

    result = update_runner.run_update()

    assert not result.ok
    assert _active() == "1.0.0" and _on_disk() == {"1.0.0"}
    assert settings.load().runtime.last_check_error == result.error
    assert not list(tmp_path.rglob("outside"))


@pytest.mark.parametrize(
    ("active", "adopted"),
    [
        ("2.0.0.dev20260520092822+45856af", True),
        ("2.2.1.dev20261031", False),
        ("3.0.0", False),
    ],
)
def test_a_shell_replaces_only_an_older_active_release(ship, active, adopted):
    shipped = "2.2.1.dev20261031"
    _activate(active)
    ship(shipped)

    result = update_runner.adopt_newer_bundle()

    assert result.ok
    assert result.skipped_reason == (None if adopted else "active-is-current")
    assert _active() == (shipped if adopted else active)
    assert _on_disk() == ({active, shipped} if adopted else {active})
    if adopted:
        assert settings.load().runtime.active_version == shipped


@pytest.mark.parametrize(
    ("shipped", "pinned", "after"),
    [
        ("2.1.0", None, "2.0.0"),
        ("2.1.1", None, "2.1.1"),
        ("2.1.1", "2.0.0", "2.0.0"),
        ("2.1.0", "2.1.0", "2.1.0"),
    ],
    ids=["left", "newer-than-left", "newer-than-pinned", "left-but-pinned"],
)
def test_going_back_lasts_until_something_newer_or_pinned_is_shipped(
    ship, shipped, pinned, after
):
    _activate("2.0.0")
    _activate("2.1.0")
    assert update_runner.rollback().version == "2.0.0"
    settings.save(settings.AppSettings(pinned_version=pinned))
    ship(shipped)
    for _ in range(2):
        assert update_runner.adopt_newer_bundle().ok
        assert _active() == after
    # who runs a setup program asks for its release
    assert update_runner.adopt_newer_bundle(asked=True).ok
    assert _active() == (after if pinned else shipped)


def test_the_release_one_left_comes_from_the_feed_only_when_asked_for(feed):
    _activate("2.0.0")
    _activate("2.1.0")
    update_runner.rollback()
    automatic = settings.UpdateConfig(mode="auto-on-launch")
    settings.save(settings.AppSettings(update=automatic))
    feed("2.1.0")
    assert update_runner.maybe_update().ok
    assert _active() == "2.0.0"
    assert update_runner.run_update().ok
    assert _active() == "2.1.0"


def test_the_start_and_the_page_share_one_answer_and_who_asks_gets_a_new_one(
    feed, monkeypatch
):
    monkeypatch.setattr(newer, "is_launcher_install", lambda: True)
    _activate("1.0.0")
    automatic = settings.UpdateConfig(mode="auto-on-launch")
    settings.save(settings.AppSettings(update=automatic))
    feed("1.0.0")
    assert newer.newer_release() is None
    feed("2.0.0")
    assert update_runner.maybe_update().ok
    assert (_active(), newer.newer_release()) == ("1.0.0", None)
    assert update_runner.probe_only().version == "2.0.0"
    # what was found then is known to all of them
    assert newer.newer_release() == "2.0.0"
    assert update_runner.maybe_update().ok
    assert _active() == "2.0.0"


@pytest.mark.parametrize("damaged", [False, True])
def test_a_release_that_is_still_here_is_fetched_again_only_when_damaged(
    feed, web, damaged
):
    """A server may run from it, and on Windows nothing can take its place then."""
    _activate("1.0.0")
    record = "kohakuterrarium/__init__.py,,\nlib.py,,4\n"
    feed(
        "2.0.0",
        members=release_members("2.0.0")
        | {
            "manifest.json": '{"version": "2.0.0", "build_id": "feed"}',
            "site-packages/lib.py": "here",
            "site-packages/lib-1.dist-info/RECORD": record,
        },
    )
    assert update_runner.run_update().ok
    assert update_runner.rollback().version == "1.0.0"
    library = paths.site_packages_dir(paths.version_dir("2.0.0")) / "lib.py"
    if damaged:
        library.unlink()
    else:
        web.fail("https://example.test/2.0.0.tar.gz", OSError("not asked for"))

    result = update_runner.run_update()

    assert result.ok and result.restart_required, result.error
    assert _active() == "2.0.0" and library.read_text() == "here"


def test_nothing_is_adopted_without_a_shipped_or_an_active_release(cfg_home, ship):
    assert update_runner.adopt_newer_bundle().skipped_reason == "nothing-to-adopt"
    ship("2.2.1")
    assert update_runner.adopt_newer_bundle().skipped_reason == "nothing-to-adopt"
    assert _active() is None


def test_a_broken_shipped_release_leaves_the_active_one(ship):
    _activate("2.0.0")
    ship("2.2.1", broken=True)
    assert not update_runner.adopt_newer_bundle().ok
    assert _active() == "2.0.0" and _on_disk() == {"2.0.0"}


@pytest.mark.parametrize(
    ("mode", "after"),
    [("manual", "1.0.0"), ("notify-on-launch", "1.0.0"), ("auto-on-launch", "2.0.0")],
)
def test_a_start_updates_only_in_the_automatic_mode(feed, mode, after):
    _activate("1.0.0")
    settings.save(settings.AppSettings(update=settings.UpdateConfig(mode=mode)))
    feed("2.0.0")
    assert update_runner.maybe_update().ok
    assert _active() == after
