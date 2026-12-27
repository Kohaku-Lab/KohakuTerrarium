"""update_runner: which release becomes the active one, from the shell and from the feed."""

import hashlib
import io
import zipfile

import pytest

from kohakuterrarium.launcher import (
    bootloader,
    feeds,
    paths,
    settings,
    tree_ops,
    update_runner,
)
from kohakuterrarium.launcher.outside.ways.table import FILES, OURS, WAYS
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


def _wheel(members: dict[str, str]) -> bytes:
    held = io.BytesIO()
    with zipfile.ZipFile(held, "w") as wheel:
        for name, text in members.items():
            wheel.writestr(name, text)
    return held.getvalue()


@pytest.fixture
def without_github(web):
    """Publish a release whose archive nobody gets; its wheels lie at PyPI and a mirror."""

    def publish(version: str, *, changed: bool = False, library: str = "lib/a.py"):
        own = {"kohakuterrarium/__init__.py": f'__version__ = "{version}"\n'}
        found = {
            f"kohakuterrarium-{version}-py3-none-any.whl": _wheel(own),
            "lib-1-py3-none-any.whl": _wheel(
                {
                    library: "a",
                    "lib-1.data/scripts/lib": "b",
                    "lib-1.data/headers/h": "c",
                }
            ),
        }
        wheels = []
        for name, body in found.items():
            url = f"{FILES}{name}"
            digest = hashlib.sha256(body).hexdigest()
            wheels.append({"url": url, "sha256": digest, "size": len(body)})
            web.fail(url, OSError("no way"))
            for mirror in WAYS[FILES]:
                web.serve(f"{mirror}{name}", b"another file" if changed else body)
        artifact = {
            "platform": feeds.current_platform_tag(),
            "py_abi": feeds.current_py_abi_tag(),
            "url": f"https://github.com/kt/{version}.tar.gz",
            "sha256": "0" * 64,
            "wheels": wheels,
            "about": {"version": version, "build_id": "feed", "session_format": 4},
        }
        web.fail(artifact["url"], OSError("no way"))
        release = {"version": version, "build_id": "feed", "artifacts": [artifact]}
        listed = {"schema": 1, "channel": "stable", "releases": [release]}
        web.fail(STABLE, OSError("no way"))
        web.serve(f"{OURS}releases/stable/stable.json", listed)

    return publish


def test_a_release_without_github_is_made_of_its_wheels(without_github):
    without_github("3.0.0")
    assert update_runner.first_install().ok
    tree = paths.version_dir("3.0.0")
    site = paths.site_packages_dir(tree)
    assert _active() == "3.0.0" and tree_ops.session_format("3.0.0") == 4
    assert (site / "lib/a.py").read_text() == "a"
    assert (site / "bin/lib").read_text() == "b"
    assert not list(tree.rglob("h"))
    assert list((paths.runtime_dir() / "downloads").iterdir()) == []

    without_github("3.0.1")
    assert update_runner.run_update().version == "3.0.1" == _active()

    # a mirror that gives other files, and a wheel that writes beside the release
    for version, offer in (
        ("3.0.2", {"changed": True}),
        ("3.0.3", {"library": "../../../outside.py"}),
    ):
        without_github(version, **offer)
        assert not update_runner.run_update().ok
        assert _active() == "3.0.1" and version not in _on_disk()
    assert not list(paths.config_home().rglob("outside.py"))


def test_the_newest_shipped_archive_counts_and_its_manifest_file_does_not(ship):
    archive = ship("2.2.2.dev20261107")
    archive.with_name("kohakuterrarium-3.0.0-win-x64.tar.zst.manifest.json").touch()
    assert update_runner.bundled_version() == "2.2.2.dev20261107"
    ship("2.2.5")
    ship("2.2.5rc1")
    assert update_runner.bundled_version() == "2.2.5"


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
