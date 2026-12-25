"""update_runner: orchestration around feed → download → smoke → swap."""

import io
import json
import tarfile

import pytest

from kohakuterrarium.launcher import paths as _p
from kohakuterrarium.launcher import settings as _s
from kohakuterrarium.launcher import tree_ops as _t
from kohakuterrarium.launcher import update_runner as _r


@pytest.fixture
def cfg_home(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    return tmp_path


def _active(version: str, build_id: str) -> None:
    """The release in use, with its folder."""
    _p.site_packages_dir(_p.version_dir(version)).mkdir(parents=True)
    _t.write_active_pointer(version, build_id=build_id)


def _make_smoke_passing_tarball(path, *, version: str) -> None:
    """Build a structurally-valid release tarball.

    Tests stub ``smoke_test_tree`` so the contents don't need to be
    runnable — we only need ``site-packages/`` + ``manifest.json``
    inside a single top-level directory so the launcher's extract +
    promote paths exercise the real shapes.
    """
    site = {
        "manifest.json": json.dumps({"version": version, "build_id": "tb"}).encode(),
        "site-packages/kohakuterrarium/__init__.py": f'__version__ = "{version}"\n'.encode(),
    }
    with tarfile.open(str(path), mode="w:gz") as tar:
        for name, data in site.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


# ── _install_from_bundled ───────────────────────────────────────────


def test_first_install_uses_bundled_when_present(monkeypatch, cfg_home):
    bundled = cfg_home / "bundled-release"
    bundled.mkdir()
    tb = bundled / "kohakuterrarium-9.9.9-linux-x64-py3.13.tar.gz"
    _make_smoke_passing_tarball(tb, version="9.9.9")
    # Point the bundled-release probe at our tmp path.
    monkeypatch.setattr(_p, "_candidate_bundled_release_dirs", lambda: [bundled])
    # Stub smoke so we don't actually need a working python install.
    monkeypatch.setattr(_r, "smoke_test_tree", lambda d: "9.9.9")

    result = _r.first_install()
    assert result.ok
    assert result.version == "9.9.9"
    # Pointer + version dir created.
    ptr = _t.read_active_pointer()
    assert ptr is not None and ptr.version == "9.9.9"
    assert _p.version_dir("9.9.9").is_dir()


def test_first_install_falls_through_when_bundled_corrupt(monkeypatch, cfg_home):
    bundled = cfg_home / "bundled-release"
    bundled.mkdir()
    # Empty file with the right name to trip the probe but fail extract.
    (bundled / "kohakuterrarium-bad-linux-x64-py3.13.tar.gz").write_bytes(b"")
    monkeypatch.setattr(_p, "_candidate_bundled_release_dirs", lambda: [bundled])
    # Make feed resolution fail too, so we surface the bundled error.
    monkeypatch.setattr(
        _r,
        "_install_from_feed",
        lambda cfg, prog, *, is_update: _r.UpdateResult(ok=False, error="offline"),
    )
    result = _r.first_install()
    assert not result.ok


def test_bundled_version_is_the_newest_of_several_archives(monkeypatch, tmp_path):
    for version in ("2.2.2.dev20261107", "2.2.5", "2.2.5rc1"):
        (tmp_path / f"kohakuterrarium-{version}-win-x64-py3.13.tar.zst").touch()
    monkeypatch.setattr(_p, "_candidate_bundled_release_dirs", lambda: [tmp_path])

    assert _r.bundled_version() == "2.2.5"


def test_bundled_manifest_sidecar_is_never_picked(monkeypatch, tmp_path):
    (tmp_path / "kohakuterrarium-3.0.0-win-x64-py3.13.tar.zst.manifest.json").touch()
    monkeypatch.setattr(_p, "_candidate_bundled_release_dirs", lambda: [tmp_path])
    assert _p.bundled_release_dir() is None
    assert _r.bundled_version() is None

    (tmp_path / "kohakuterrarium-2.2.5-win-x64-py3.13.tar.zst").touch()
    assert _r.bundled_version() == "2.2.5"


# ── _install_from_feed never goes backwards ─────────────────────────


class _Target:
    def __init__(self, version):
        self.version = version


def _feed_install(monkeypatch, cfg_home, *, active, feed, pinned=None):
    _active(active, "b")
    monkeypatch.setattr(_r, "resolve_feed", lambda cfg: _Target(feed))
    downloaded = []
    monkeypatch.setattr(
        _r,
        "_download_smoke_swap",
        lambda target, progress, **_: downloaded.append(target.version)
        or _r.UpdateResult(ok=True, version=target.version),
    )
    cfg = _s.AppSettings()
    cfg.pinned_version = pinned
    result = _r._install_from_feed(cfg, lambda *a: None, is_update=True)
    return result, downloaded


def test_an_update_never_replaces_the_active_release_with_an_older_one(
    monkeypatch, cfg_home
):
    result, downloaded = _feed_install(
        monkeypatch, cfg_home, active="2.2.1.dev20261031", feed="2.2.0"
    )
    assert result.ok and result.skipped_reason == "up-to-date"
    assert downloaded == []


def test_an_update_installs_a_newer_release(monkeypatch, cfg_home):
    result, downloaded = _feed_install(
        monkeypatch, cfg_home, active="2.2.1.dev11", feed="2.2.1.dev20261031"
    )
    assert result.skipped_reason is None
    assert downloaded == ["2.2.1.dev20261031"]


def test_a_pinned_version_may_be_older_than_the_active_release(monkeypatch, cfg_home):
    result, downloaded = _feed_install(
        monkeypatch,
        cfg_home,
        active="2.2.1.dev20261031",
        feed="2.2.0",
        pinned="2.2.0",
    )
    assert downloaded == ["2.2.0"]


# ── adopt_newer_bundle ──────────────────────────────────────────────


def _bundle(monkeypatch, cfg_home, version):
    bundled = cfg_home / "bundled-release"
    bundled.mkdir(exist_ok=True)
    _make_smoke_passing_tarball(
        bundled / f"kohakuterrarium-{version}-linux-x64-py3.13.tar.gz", version=version
    )
    monkeypatch.setattr(_p, "_candidate_bundled_release_dirs", lambda: [bundled])
    monkeypatch.setattr(_r, "smoke_test_tree", lambda d: version)


def test_adopt_newer_bundle_replaces_an_older_active_release(monkeypatch, cfg_home):
    _active("2.0.0.dev20260520092822+45856af", "bundled")
    _bundle(monkeypatch, cfg_home, "2.2.1.dev20261031")

    result = _r.adopt_newer_bundle()

    assert result.ok and result.skipped_reason is None
    assert _t.read_active_pointer().version == "2.2.1.dev20261031"
    assert _p.version_dir("2.2.1.dev20261031").is_dir()
    assert _s.load().runtime.active_version == "2.2.1.dev20261031"


@pytest.mark.parametrize("active", ["2.2.1.dev20261031", "3.0.0"])
def test_adopt_newer_bundle_keeps_an_active_release_that_is_not_older(
    monkeypatch, cfg_home, active
):
    _active(active, "feed")
    _bundle(monkeypatch, cfg_home, "2.2.1.dev20261031")

    result = _r.adopt_newer_bundle()

    assert result.ok and result.skipped_reason == "active-is-current"
    pointer = _t.read_active_pointer()
    assert (pointer.version, pointer.build_id) == (active, "feed")


def test_adopt_newer_bundle_without_a_bundle_or_pointer_does_nothing(
    monkeypatch, cfg_home
):
    monkeypatch.setattr(_p, "_candidate_bundled_release_dirs", lambda: [])
    assert _r.adopt_newer_bundle().skipped_reason == "nothing-to-adopt"
    _bundle(monkeypatch, cfg_home, "2.2.1")
    assert _r.adopt_newer_bundle().skipped_reason == "nothing-to-adopt"


def test_adopt_newer_bundle_failure_leaves_the_active_release(monkeypatch, cfg_home):
    _active("2.0.0", "bundled")
    bundled = cfg_home / "bundled-release"
    bundled.mkdir()
    (bundled / "kohakuterrarium-2.2.1-linux-x64-py3.13.tar.gz").write_bytes(b"")
    monkeypatch.setattr(_p, "_candidate_bundled_release_dirs", lambda: [bundled])

    result = _r.adopt_newer_bundle()

    assert not result.ok
    assert _t.read_active_pointer().version == "2.0.0"


@pytest.mark.parametrize(
    "brought, pinned, after",
    [
        ("2.1.0", None, "2.0.0"),
        ("2.1.1", None, "2.1.1"),
        ("2.1.1", "2.0.0", "2.0.0"),
        ("2.1.0", "2.1.0", "2.1.0"),
    ],
)
def test_going_back_lasts_until_something_newer_or_pinned_comes(
    monkeypatch, cfg_home, brought, pinned, after
):
    for version in ("2.1.0", "2.0.0"):
        _active(version, "bundled")
        said = {"version": version, "generated_at": version}
        (_p.version_dir(version) / "manifest.json").write_text(json.dumps(said))
    _t.write_active_pointer("2.1.0")
    assert _r.rollback().version == "2.0.0"
    _s.save(_s.AppSettings(pinned_version=pinned))
    _bundle(monkeypatch, cfg_home, brought)

    assert _r.adopt_newer_bundle().ok
    assert _t.read_active_pointer().version == after


@pytest.mark.parametrize("unasked, installed", [(True, []), (False, ["2.1.0"])])
def test_the_version_left_comes_again_only_when_it_is_asked_for(
    monkeypatch, cfg_home, unasked, installed
):
    _active("2.0.0", "feed")
    _t.note_left(_t.ActivePointer("2.1.0", "feed", ""))
    monkeypatch.setattr(_r, "resolve_feed", lambda cfg, **_: _Target("2.1.0"))
    downloaded = []
    monkeypatch.setattr(
        _r,
        "_download_smoke_swap",
        lambda target, progress, **_: downloaded.append(target.version)
        or _r.UpdateResult(ok=True, version=target.version),
    )
    _s.save(_s.AppSettings(update=_s.UpdateConfig(mode="auto-on-launch")))

    assert (_r.maybe_update() if unasked else _r.run_update()).ok
    assert downloaded == installed


# ── _install_from_feed via run_update ──────────────────────────────


def test_run_update_skips_when_same_version(monkeypatch, cfg_home):
    # Pre-seed active pointer.
    _active("1.5.1", "b")
    target = _r.ReleaseTarget = type(
        "T",
        (),
        {
            "version": "1.5.1",
            "build_id": "b",
            "url": "https://x",
            "sha256": "0" * 64,
            "size_bytes": 0,
            "platform": "linux-x64",
            "py_abi": "cp313",
            "release_notes_url": None,
        },
    )()
    monkeypatch.setattr(_r, "resolve_feed", lambda cfg, **k: target)
    result = _r.run_update()
    assert result.ok
    assert result.skipped_reason == "up-to-date"


def test_run_update_happy_path(monkeypatch, cfg_home):
    """Full happy path: feed → download → extract → smoke → swap pointer."""
    new_tar = cfg_home / "incoming.tar.gz"
    _make_smoke_passing_tarball(new_tar, version="2.0.0")

    class _Target:
        version = "2.0.0"
        build_id = "tb"
        url = "https://example.test/x.tar.gz"
        sha256 = "0" * 64
        size_bytes = 0
        platform = "linux-x64"
        py_abi = "cp313"
        release_notes_url = None

    monkeypatch.setattr(_r, "resolve_feed", lambda cfg, **k: _Target())

    def fake_fetch_and_extract(url, sha, tarball_cache, extract_dir, **_):
        # Pretend we downloaded the tarball + extracted it into extract_dir.
        # We simulate by extracting our prebuilt fixture tar into extract_dir.
        import tarfile as _tf
        import shutil as _sh

        if extract_dir.exists():
            _sh.rmtree(extract_dir)
        extract_dir.mkdir(parents=True)
        with _tf.open(str(new_tar), mode="r:gz") as t:
            t.extractall(str(extract_dir), filter="data")

    monkeypatch.setattr(_r, "fetch_and_extract", fake_fetch_and_extract)
    monkeypatch.setattr(_r, "smoke_test_tree", lambda d: "2.0.0")

    result = _r.run_update()
    assert result.ok, result.error
    assert result.version == "2.0.0"
    assert result.restart_required
    ptr = _t.read_active_pointer()
    assert ptr is not None and ptr.version == "2.0.0"


def test_run_update_aborts_on_smoke_failure(monkeypatch, cfg_home):
    new_tar = cfg_home / "incoming.tar.gz"
    _make_smoke_passing_tarball(new_tar, version="2.0.0")

    class _Target:
        version = "2.0.0"
        build_id = ""
        url = "https://example.test/x.tar.gz"
        sha256 = "0" * 64
        size_bytes = 0
        platform = "linux-x64"
        py_abi = "cp313"
        release_notes_url = None

    monkeypatch.setattr(_r, "resolve_feed", lambda cfg, **k: _Target())

    def fake_fetch_and_extract(url, sha, tarball_cache, extract_dir, **_):
        import tarfile as _tf
        import shutil as _sh

        if extract_dir.exists():
            _sh.rmtree(extract_dir)
        extract_dir.mkdir(parents=True)
        with _tf.open(str(new_tar), mode="r:gz") as t:
            t.extractall(str(extract_dir), filter="data")

    monkeypatch.setattr(_r, "fetch_and_extract", fake_fetch_and_extract)

    def boom(_d):
        raise _t.TreeOpError("kt --version returned 1")

    monkeypatch.setattr(_r, "smoke_test_tree", boom)

    result = _r.run_update()
    assert not result.ok
    assert "smoke" in (result.error or "")
    # Partial cleaned up.
    assert not _t.partial_dir_for("2.0.0").exists()


# ── rollback ────────────────────────────────────────────────────────


def test_rollback_reverts_pointer(monkeypatch, cfg_home):
    # Lay down two installed versions.
    for v in ("1.0.0", "1.1.0"):
        root = _p.version_dir(v)
        (root / "site-packages").mkdir(parents=True, exist_ok=True)
        (root / "manifest.json").write_text(
            json.dumps({"version": v}), encoding="utf-8"
        )
    import os as _os

    _os.utime(_p.version_dir("1.0.0"), (1000, 1000))
    _os.utime(_p.version_dir("1.1.0"), (2000, 2000))
    _t.write_active_pointer("1.1.0")
    result = _r.rollback()
    assert result.ok
    assert result.version == "1.0.0"


# ── maybe_update mode dispatch ──────────────────────────────────────


class TestMaybeUpdateModes:
    def test_manual(self, monkeypatch, cfg_home):
        s = _s.AppSettings(update=_s.UpdateConfig(mode="manual"))
        _s.save(s)
        result = _r.maybe_update()
        assert result.skipped_reason == "manual"

    def test_notify_only(self, monkeypatch, cfg_home):
        s = _s.AppSettings(update=_s.UpdateConfig(mode="notify-on-launch"))
        _s.save(s)
        result = _r.maybe_update()
        assert result.skipped_reason == "notify-only"
