"""Integration journey for the 06b launcher.

One single ``TestLauncherJourney`` class, one fat test method that
drives:

  what a person reads when nothing can start, in their language
  → settings → bundled first_install → run_update (no-op) → manifest
  fetch (``opened`` monkeypatched) → run_update with full
  download→extract→smoke→pointer-swap → rollback
  → KT moves to a newer Python, with releases for the old one → reset
  → the same home under a KT a package manager installed
  → what that KT no longer uses, listed and deleted.

Per ``tests/README.md`` the integration tier holds at most one
workflow function per folder; this file IS that function for the
``launcher`` folder. Do NOT add additional ``def test_*`` here —
fatten this one.

We monkeypatch ``opened`` of the two modules that use it rather than booting a real
loopback HTTPServer. macOS CI runners (and some sandboxed Linux
environments) deadlock inside ``server_bind`` →
``socket.getfqdn("127.0.0.1")`` → ``gethostbyaddr`` because their
DNS resolver chain refuses to answer for the loopback address. The
test gets the same coverage by intercepting the network boundary one
function deeper.
"""

import argparse
import errno
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import urllib.error

from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.routes.app import update as app_update
from kohakuterrarium.cli.install.self_update import self_update_cli
from kohakuterrarium.hosting.installs.follow import leave_older_copies
from kohakuterrarium.hosting.installs.shims import build_plan
from kohakuterrarium.cli.uninstall.command import self_uninstall_cli
from kohakuterrarium.cli.install.told import format_version_report
from kohakuterrarium.launcher import bootloader as _boot
from kohakuterrarium.launcher import downloader as _dl
from kohakuterrarium.launcher import feeds as _feeds
from kohakuterrarium.launcher import paths as _paths
from kohakuterrarium.launcher import settings as _settings
from kohakuterrarium.launcher import tree_ops as _tree
from kohakuterrarium.launcher import update_runner as _runner
from kohakuterrarium.launcher._lock import UpdateLock
from kohakuterrarium.launcher.package_install import package_install
from kohakuterrarium.launcher.trouble import words as _words
from kohakuterrarium.utils.wording.language import prefer

# ── a fake of ``opened``: routes URLs to in-memory payloads ────────────────


class _FakeResponse:
    def __init__(self, body: bytes, headers: dict | None = None, code: int = 200):
        self._body = body
        self._code = code
        self.headers = headers or {
            "ETag": '"x"',
            "Content-Length": str(len(body)),
        }

    def read(self, size: int = -1) -> bytes:
        if size < 0:
            chunk = self._body
            self._body = b""
            return chunk
        chunk = self._body[:size]
        self._body = self._body[size:]
        return chunk

    def getcode(self) -> int:
        return self._code

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class _Routes:
    """Maps URL paths to response bodies (and a 404 fallback)."""

    def __init__(self):
        self.map: dict[str, bytes] = {}

    def add(self, url: str, body: bytes) -> None:
        self.map[url] = body

    def fetch(self, url: str) -> _FakeResponse:
        for key, body in self.map.items():
            if url == key or url.endswith(key):
                return _FakeResponse(body)
        # 404 — surface as URLError so the production cache-fallback
        # path can be exercised too.
        raise _feeds.urllib.error.HTTPError(url, 404, "not found", {}, None)


# ── Tarball builder ─────────────────────────────────────────────────


def _build_release_tarball(path, *, version: str, **said) -> str:
    said = {"version": version, "build_id": "tb", **said}
    members = {
        "manifest.json": json.dumps(said).encode(),
        "site-packages/kohakuterrarium/__init__.py": (
            f'__version__ = "{version}"\n'
        ).encode(),
    }
    with tarfile.open(str(path), mode="w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _package(root, *, manager: str, package: str, version: str | None):
    """The files of an installed package; without ``version`` its release is packed."""
    python = root / "python" / "bin" / "python3"
    python.parent.mkdir(parents=True)
    python.write_text("")
    (root / "installed-by.json").write_text(
        json.dumps({"manager": manager, "package": package})
    )
    if version is not None:
        site = root / "release" / "site-packages" / "kohakuterrarium"
        site.mkdir(parents=True)
        (site / "__init__.py").write_text(f'__version__ = "{version}"\n')
        (root / "release" / "manifest.json").write_text(
            json.dumps({"version": version, "build_id": "pkg", "channel": "stable"})
        )
    return python


def _wrapper(folder, python) -> str:
    """The ``kt`` that ``kt shims`` writes for ``python``, in ``folder``."""
    plan = build_plan(target_dir=folder, runtime=(str(python), str(python)))
    folder.mkdir()
    plan.items[0].dest.write_text(plan.items[0].content, encoding="utf-8")
    return str(plan.items[0].dest)


# ── The single integration workflow ────────────────────────────────


class TestLauncherJourney:
    def test_full_journey(self, monkeypatch, tmp_path, capsys):
        # ── Setup: isolate config dir, point bundled-release at fixture.
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        bundled = tmp_path / "bundled-release"
        bundled.mkdir()
        bundled_tar = bundled / "kohakuterrarium-1.0.0-linux-x64-py3.13.tar.gz"
        _build_release_tarball(bundled_tar, version="1.0.0")
        monkeypatch.setattr(
            _paths, "_candidate_bundled_release_dirs", lambda: [bundled]
        )
        # Stub smoke so we don't need a working python on the version tree.
        monkeypatch.setattr(_runner, "smoke_test_tree", lambda d: "stub-ok")

        # ── 0. Nothing can start: the person reads why, in the language of the system.
        monkeypatch.setenv("KT_LAUNCHER_TERMINAL", "1")
        monkeypatch.setenv("LC_ALL", "zh_TW.UTF-8")

        def read_by_the_person() -> str:
            assert _boot.main([]) == 5
            assert _tree.read_active_pointer() is None
            return capsys.readouterr().err

        def in_chinese(sentence: str) -> str:
            text = _words.WORDS[sentence][0]
            return text.format(folder=_paths.runtime_dir(), site=_feeds.SITE)

        def no_network(*_, **__):
            raise urllib.error.URLError(PermissionError(errno.EACCES, "firewall"))

        # the disk refuses what the bundled release unpacks; it is not a network trouble
        for number, sentence in (
            (errno.ENOSPC, _words.DISK_FULL),
            (errno.EACCES, _words.NOT_WRITABLE),
        ):
            with monkeypatch.context() as refused:
                refused.setattr(_feeds, "opened", no_network)

                def refuse(*_, number=number, **__):
                    raise OSError(number, "refused")

                refused.setattr(_dl.os, "utime", refuse)
                assert in_chinese(sentence) in read_by_the_person()
        with UpdateLock(_paths.lock_path()):
            assert in_chinese(_words.BUSY) in read_by_the_person()
        with monkeypatch.context() as offline:
            offline.setattr(_paths, "_candidate_bundled_release_dirs", lambda: [])
            offline.setattr(_feeds, "opened", no_network)
            assert in_chinese(_words.NO_DOWNLOAD) in read_by_the_person()
            for_former = {"platform": _feeds.current_platform_tag(), "py_abi": "cp30"}
            only_other = {"version": "9.0.0", "artifacts": [for_former]}
            of_stable = {"schema": 1, "channel": "stable"}
            # a list that is wrong is no fault of what is installed here
            for listed, sentence in (
                ({"channel": "stable"}, _words.NO_LIST),
                ([], _words.NO_LIST),
                ({**of_stable, "releases": []}, _words.NOT_OFFERED),
                ({**of_stable, "releases": [only_other]}, _words.NO_RELEASE),
            ):
                body = json.dumps(listed).encode()
                offline.setattr(
                    _feeds, "opened", lambda *_, body=body, **__: _FakeResponse(body)
                )
                assert in_chinese(sentence) in read_by_the_person()
        shutil.rmtree(_paths.manifest_cache_dir())
        monkeypatch.delenv("KT_LAUNCHER_TERMINAL")
        monkeypatch.setenv("LC_ALL", "en_US.UTF-8")

        # ── 1. First install consumes the bundled tarball.
        result = _runner.first_install()
        assert result.ok, result.error
        assert result.version == "1.0.0"
        ptr = _tree.read_active_pointer()
        assert ptr is not None and ptr.version == "1.0.0"

        cfg = _settings.load()
        assert cfg.runtime.active_version == "1.0.0"

        # ── 2. Stage the feed: tarball + manifest registered in the
        # _Routes table, ``opened`` monkeypatched everywhere it gets used.
        new_tar_bytes_path = tmp_path / "release_2.0.0.tar.gz"
        sha = _build_release_tarball(new_tar_bytes_path, version="2.0.0")
        tarball_url = "https://example.test/release/x.tar.gz"
        manifest_url = "https://example.test/stable.json"
        manifest = {
            "schema": 1,
            "channel": "stable",
            "generated_at": "2026-05-19T00:00:00+00:00",
            "releases": [
                {
                    "version": "2.0.0",
                    "build_id": "newer",
                    "release_notes_url": None,
                    "artifacts": [
                        {
                            "platform": _feeds.current_platform_tag(),
                            "py_abi": _feeds.current_py_abi_tag(),
                            "url": tarball_url,
                            "sha256": sha,
                            "size_bytes": new_tar_bytes_path.stat().st_size,
                        }
                    ],
                }
            ],
        }
        routes = _Routes()
        routes.add(manifest_url, json.dumps(manifest).encode("utf-8"))
        routes.add(tarball_url, new_tar_bytes_path.read_bytes())

        def fake_opened(req, *_, **__):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            return routes.fetch(url)

        # Both ``feeds.py`` (manifest fetch) and ``downloader.py``
        # (tarball fetch) reach the outside through ``opened``.
        monkeypatch.setattr(_feeds, "opened", fake_opened)
        monkeypatch.setattr(_dl, "opened", fake_opened)
        # The manifest URL composer normally goes via the GitHub
        # Releases CDN — redirect to our fake host.
        monkeypatch.setattr(_feeds, "manifest_url", lambda s: manifest_url)

        # ── 3. Run an update; should pick up 2.0.0 from the feed.
        monkeypatch.setattr(
            sys, "executable", str(_paths.version_dir("1.0.0") / "bin" / "python")
        )
        app = FastAPI()
        app.state.lab_mode = "standalone"
        app.include_router(app_update.router, prefix="/api/app")
        app.include_router(app_update.ws_router)
        with TestClient(app) as client:
            ack = client.post("/api/app/update")
            assert ack.status_code == 200
            frames = []
            with client.websocket_connect(ack.json()["websocket"]) as ws:
                while True:
                    frame = ws.receive_json()
                    frames.append(frame)
                    if "status" in frame:
                        break
        assert frames[-1]["status"] == "ok", frames[-1]
        assert frames[-1]["version"] == "2.0.0"
        phases = [f["phase"] for f in frames[:-1]]
        assert list(dict.fromkeys(phases)) == [
            *("resolve", "download", "extract", "smoke", "done")
        ]
        percents = [f["percent"] for f in frames]
        assert percents == sorted(percents)
        assert _tree.read_active_pointer().version == "2.0.0"
        assert _paths.version_dir("1.0.0").is_dir()  # prior preserved
        assert _paths.version_dir("2.0.0").is_dir()

        # ── 4. Second update is a no-op (still 2.0.0 in the manifest).
        result = _runner.run_update()
        assert result.ok
        assert result.skipped_reason == "up-to-date"

        # ── 4a. Without a connection nobody is told that this one is the newest.
        def no_connection(*_, **__):
            raise OSError("no connection")

        with monkeypatch.context() as away:
            away.setattr(_feeds, "opened", no_connection)
            assert _runner.run_update().ok is False

        # ── 4b. With automatic updates a start in a terminal that finds nothing newer
        # says nothing, and none comes before a command that is about KT itself: going
        # back would only undo that one.
        cfg = _settings.load()
        by_hand, cfg.update.mode = cfg.update.mode, "auto-on-launch"
        _settings.save(cfg)
        newer = {**manifest["releases"][0], "version": "2.1.0"}
        with monkeypatch.context() as terminal:
            terminal.setenv("KT_LAUNCHER_TERMINAL", "1")
            capsys.readouterr()
            assert _boot.prepare(["run"]).version == "2.0.0"
            routes.add(
                manifest_url, json.dumps({**manifest, "releases": [newer]}).encode()
            )
            assert _boot.prepare(["self-update", "--rollback"]).version == "2.0.0"
            assert capsys.readouterr().err == ""
        routes.add(manifest_url, json.dumps(manifest).encode("utf-8"))
        cfg = _settings.load()
        cfg.update.mode = by_hand
        _settings.save(cfg)

        # ── 5. Rollback flips pointer back to 1.0.0.
        result = _runner.rollback()
        assert result.ok
        assert result.version == "1.0.0"
        assert _tree.read_active_pointer().version == "1.0.0"

        # ── 5a. The app brings a newer Python: it runs what is there for that one, else
        # the release it brings, even an older one; never one for the Python before.
        former = _paths.version_dir("2.5.0")
        (former / "site-packages" / "kohakuterrarium").mkdir(parents=True)
        (former / "manifest.json").write_text(
            json.dumps({"version": "2.5.0", "py_abi": "cp30"})
        )
        _tree.write_active_pointer("2.5.0")
        assert _boot.prepare([]).version == "2.0.0"
        assert _tree.read_active_pointer().version == "2.0.0"
        for version in ("1.0.0", "2.0.0"):
            shutil.rmtree(_paths.version_dir(version))
        _tree.write_active_pointer("2.5.0")
        assert _boot.prepare([]).version == "1.0.0"
        assert _tree.read_active_pointer().version == "1.0.0"
        assert _runner.rollback().ok is False

        # ── 5b. The terminal shares the releases and brings none: what runs there is
        # used, else one is fetched, whatever the pin and the update mode say.
        monkeypatch.setattr(_paths, "_candidate_bundled_release_dirs", lambda: [])
        _tree.write_active_pointer("2.5.0")
        assert _boot.prepare([]).version == "1.0.0"
        assert _tree.read_active_pointer().version == "2.5.0"
        shutil.rmtree(_paths.version_dir("1.0.0"))
        artifact = manifest["releases"][0]["artifacts"][0]
        for_former = {
            "version": "2.5.0",
            "artifacts": [{**artifact, "py_abi": "cp30"}],
        }
        manifest["releases"].append(for_former)
        routes.add(manifest_url, json.dumps(manifest).encode("utf-8"))
        cfg = _settings.load()
        cfg.pinned_version, cfg.update.mode = "2.5.0", "manual"
        _settings.save(cfg)
        assert _boot.prepare([]).version == "2.0.0"

        # ── 5c. The newest release is only for another Python: KT starts as it is, and
        # who asks for updates learns that it has to be installed anew.
        cfg.pinned_version, cfg.update.mode = None, "auto-on-launch"
        _settings.save(cfg)
        newest = {**for_former, "version": "3.5.0"}
        manifest["releases"].insert(0, newest)
        routes.add(manifest_url, json.dumps(manifest).encode("utf-8"))
        assert _boot.prepare([]).version == "2.0.0"
        assert _runner.run_update().ok is False
        with TestClient(app) as client:
            probe = client.post("/api/app/feeds/probe").json()
            assert (probe["reinstall"], probe["update_available"]) == ("3.5.0", False)
            assert probe["latest_version"] == "3.5.0"
        asked = argparse.Namespace(
            check_only=False,
            dry_run=False,
            rollback=False,
            channel=None,
            feed_url=None,
            pin=None,
        )
        prefer("de")
        assert self_update_cli(asked) == 1
        prefer(None)
        said = capsys.readouterr().out
        assert "3.5.0 braucht" in said and probe["site"] in said
        monkeypatch.setattr(
            _paths, "_candidate_bundled_release_dirs", lambda: [bundled]
        )

        # ── 6. Reset wipes versions and re-runs first_install (bundled).
        result = _runner.reset()
        assert result.ok
        assert result.version == "1.0.0"
        # After reset, only the bundled version exists on disk.
        installed = {p.version for p in _tree.list_installed_versions()}
        assert installed == {"1.0.0"}

        # ── 6a. Somebody deleted the release that is in use: the app brings its own back.
        shutil.rmtree(_paths.version_dir("1.0.0"))
        assert _boot.prepare([]).version == "1.0.0"
        assert _paths.version_dir("1.0.0").is_dir()

        # ── 7. Settings round-trip survived everything.
        cfg = _settings.load()
        assert cfg.runtime.active_version == "1.0.0"

        # ── 8. The user installs KT with a package manager: its release runs, and
        # neither the versions of the home folder nor the feed get in its way.
        python = _package(
            tmp_path / "usr-lib-kt", manager="brew", package="kt-own", version="1.5.0"
        )
        monkeypatch.setattr(sys, "executable", str(python))
        cfg.update.mode = "auto-on-launch"
        _settings.save(cfg)
        started = _boot.prepare([])
        assert started.version == "1.5.0"
        assert started.site_packages.is_relative_to(tmp_path / "usr-lib-kt")

        update = "brew update && brew upgrade kt-own"
        with TestClient(app) as client:
            state = client.get("/api/app/state").json()
            assert state["active"]["version"] == "1.5.0"
            assert (state["installed"], state["package"]["update"]) == ([], update)
            probe = client.post("/api/app/feeds/probe").json()
            # a package brings the Python that its newest release needs
            assert (probe["latest_version"], probe["update_available"]) == (
                "3.5.0",
                True,
            )
            for refused in ("update", "rollback"):
                answer = client.post(f"/api/app/{refused}")
                assert answer.status_code == 409 and update in answer.json()["detail"]

        # ── 9. A terminal finds the one-line install first: both are named.
        monkeypatch.setenv(
            "PATH",
            os.pathsep.join(str(tmp_path / name) for name in ("home-bin", "usr-bin")),
        )
        home = _wrapper(tmp_path / "home-bin", _paths.terminal_dir() / "python")
        system = _wrapper(tmp_path / "usr-bin", python)
        report = format_version_report()
        assert report.index(home) < report.index(system)
        asked = argparse.Namespace(
            check_only=False,
            dry_run=False,
            rollback=False,
            channel="nightly",
            feed_url=None,
            pin=None,
        )
        assert self_update_cli(asked) == 2
        said = capsys.readouterr().out
        assert update in said and home in said and "3.5.0" in said
        assert _settings.load().channel == "stable"

        # ── 10. Leaving it touches neither the package, nor the other install, nor data.
        monkeypatch.setenv("KT_PYTHON", str(python))
        monkeypatch.setenv("KT_BOOTSTRAP_DIR", str(tmp_path / "usr-lib-kt/bootstrap"))
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
        assert self_uninstall_cli(argparse.Namespace(purge=False, yes=True)) == 0
        assert "brew uninstall kt-own" in capsys.readouterr().out
        assert python.is_file() and os.path.isfile(home)
        assert {p.version for p in _tree.list_installed_versions()} == {"1.0.0"}
        monkeypatch.delenv("KT_BOOTSTRAP_DIR")

        # ── 11. A package whose release is packed runs that very version, beside the
        # one-line install, on a copy of the package's Python, so that an update takes
        # nothing away from it; older copies go once the newest has started.
        python = _package(tmp_path / "app", manager="brew", package="kt", version=None)
        monkeypatch.setattr(sys, "executable", str(python))
        packed = tmp_path / "app" / "bundled-release"
        packed.mkdir()
        for version in ("0.7.0", "0.8.0", "0.9.0"):
            for old in packed.iterdir():
                old.unlink()
            name = f"kohakuterrarium-{version}-linux-x64-py3.13.tar.gz"
            _build_release_tarball(packed / name, version=version)
            assert _boot.prepare([]).version == version
        copies = _paths.package_releases_dir()
        kept = {"0.7.0", "0.8.0", "0.9.0"}
        for version, stay in (("0.8.0", kept), ("0.9.0", {"0.9.0"})):
            copy = _paths.python_for(copies / version)
            assert copy.is_relative_to(copies / version)
            monkeypatch.setattr(sys, "executable", str(copy))
            brewed = package_install()
            assert (brewed.copy, brewed.root) == (copies / version, tmp_path / "app")
            assert _boot.prepare([]).version == version
            leave_older_copies()
            assert {tree.name for tree in copies.iterdir()} == stay
        assert _tree.read_active_pointer().version == "1.0.0"

        # ── 12. apt installs KT and never uses the versions of the home folder, nor the
        # libraries for another Python; the page names our source and deletes both.
        python = _package(
            tmp_path / "apt", manager="apt", package="kt", version="3.0.0"
        )
        monkeypatch.setattr(sys, "executable", str(python))
        own = _paths.package_deps_prefix()
        for folder in (own, own.with_name("cp30")):
            folder.mkdir(parents=True)
            (folder / "library.py").write_text("x = 1")
        with TestClient(app) as client:
            add_source = client.get("/api/app/state").json()["package"]["add_source"]
            assert "/etc/apt/sources.list.d/kohakuterrarium.sources" in add_source
            listed = client.get("/api/app/old-copies").json()
            rows = {row["id"]: row for row in listed["items"]}
            assert set(rows) == {"release/1.0.0", "libraries/cp30"}
            assert rows["libraries/cp30"]["version"] == "3.0"
            assert rows["libraries/cp30"]["bytes"] == 5
            # this KT's own folder is not to be had by its name
            ids = [*rows, f"libraries/{own.name}"]
            left = client.post("/api/app/old-copies/delete", json={"ids": ids}).json()
        assert left == {"items": [], "bytes": 0, "kept": []}
        assert _tree.list_installed_versions() == []
        assert _tree.read_active_pointer() is None
        assert (own / "library.py").is_file()
        assert _boot.prepare([]).version == "3.0.0"

        # ── 13. Somebody packs KT for a package manager that KT does not know: it is left
        # to that one all the same, and no command is made up. The copy it runs from says
        # the same, with the commands the packager wrote.
        cfg.update.mode = "auto-on-launch"
        _settings.save(cfg)
        monkeypatch.setenv("LC_ALL", "C")
        leave = argparse.Namespace(purge=False, yes=True)
        removes = "sudo pacman -R {package}\x1b[2J\n"
        for manager, more, shown, removed in (
            ("external", {}, "", "Remove the package kt-bin there."),
            ("pacman", {}, "pacman", "Remove the package kt-bin there."),
            (
                "external",
                {"name": "pacman (AUR)", "remove": removes, "update": 5},
                "pacman (AUR)",
                "sudo pacman -R kt-bin[2J",
            ),
        ):
            root = tmp_path / f"other-{shown}"
            python = _package(root, manager=manager, package="kt-bin", version=None)
            mark = root / "installed-by.json"
            mark.write_text(json.dumps(json.loads(mark.read_text()) | more))
            (root / "bundled-release").mkdir()
            name = "kohakuterrarium-3.0.0-linux-x64-py3.13.tar.gz"
            _build_release_tarball(root / "bundled-release" / name, version="3.0.0")
            monkeypatch.setattr(sys, "executable", str(python))
            shutil.rmtree(copies, ignore_errors=True)
            assert _boot.prepare([]).version == "3.0.0"
            copy = _paths.python_for(copies / "3.0.0")
            monkeypatch.setattr(sys, "executable", str(copy))
            assert _boot.prepare(["--install"]).exit_code == 2
            with TestClient(app) as client:
                package = client.get("/api/app/state").json()["package"]
                assert (package["manager"], package["update"]) == (shown, "")
                assert client.post("/api/app/update").status_code == 409
            capsys.readouterr()
            assert self_update_cli(asked) == 2
            said = capsys.readouterr().out
            assert "3.5.0" in said and f"managed by {shown or 'an external'}" in said
            assert "apt" not in said and "None" not in said
            assert self_uninstall_cli(leave) == 0
            assert removed in capsys.readouterr().out
            assert python.is_file()
        assert _tree.list_installed_versions() == []
