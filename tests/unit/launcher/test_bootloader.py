"""Unit tests for the launcher bootloader's ``prepare`` orchestration.

The GUI backends are blocked so the first-launch splash runs headless;
everything else (settings, update lock, bundled-release extract, smoke,
pointer swap) is the real launcher code against a temp config dir.
"""

import io
import json
import logging
import os
import shutil
import subprocess
import sys
import tarfile
import types
from pathlib import Path

import pytest

from kohakuterrarium.launcher import bootloader
from kohakuterrarium.launcher import paths as _paths
from kohakuterrarium.launcher import settings as _settings
from kohakuterrarium.launcher import tree_ops as _tree
from kohakuterrarium.launcher import update_runner as _runner
from kohakuterrarium.launcher.feeds import FeedError


def _make_release_tarball(path, *, version: str) -> None:
    members = {
        "manifest.json": json.dumps({"version": version, "build_id": "tb"}).encode(),
        "site-packages/kohakuterrarium/__init__.py": (
            f'__version__ = "{version}"\n'.encode()
        ),
    }
    with tarfile.open(str(path), mode="w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


@pytest.fixture
def headless(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "cfg"))
    monkeypatch.setitem(sys.modules, "webview", None)
    monkeypatch.setitem(sys.modules, "tkinter", None)
    # The terminal-frame linger is UX only; keep the suite fast.
    monkeypatch.setattr(bootloader, "time", types.SimpleNamespace(sleep=lambda s: None))
    return tmp_path


class TestPrepare:
    def test_first_launch_installs_bundled_release_then_reuses_it(
        self, monkeypatch, headless
    ):
        bundled = headless / "bundled-release"
        bundled.mkdir()
        _make_release_tarball(
            bundled / "kohakuterrarium-9.9.9-win-x64-py3.13.tar.gz", version="9.9.9"
        )
        monkeypatch.setattr(
            _paths, "_candidate_bundled_release_dirs", lambda: [bundled]
        )

        result = bootloader.prepare([])

        assert result.done is False
        assert result.exit_code == 0
        assert result.error is None
        assert result.version == "9.9.9"
        expected_site = _paths.site_packages_dir(_paths.version_dir("9.9.9"))
        assert result.site_packages == expected_site
        assert (expected_site / "kohakuterrarium" / "__init__.py").is_file()
        assert _tree.read_active_pointer().version == "9.9.9"
        assert _settings.load().runtime.active_version == "9.9.9"

        # Second launch: pointer present, notify-on-launch default → no
        # install work, same tree handed back.
        again = bootloader.prepare([])
        assert again.done is False
        assert again.site_packages == expected_site
        assert again.version == "9.9.9"

    def test_install_mode_installs_with_text_progress_and_exits(
        self, monkeypatch, headless, capsys
    ):
        """``--install`` (the one-line installers): installed with progress lines on stderr
        and done, no handoff; a feed the settings refuse fails instead of falling back.
        """
        bundled = headless / "bundled-release"
        bundled.mkdir()
        _make_release_tarball(
            bundled / "kohakuterrarium-9.9.9-win-x64-py3.13.tar.gz", version="9.9.9"
        )
        monkeypatch.setattr(
            _paths, "_candidate_bundled_release_dirs", lambda: [bundled]
        )

        result = bootloader.prepare(["--install", "--channel", "nightly"])

        assert result.done is True and result.exit_code == 0
        assert _tree.read_active_pointer().version == "9.9.9"
        assert _settings.load().channel == "nightly"
        err = capsys.readouterr().err
        assert "100.0%" in err and "9.9.9 is installed" in err

        damaged = _paths.site_packages_dir(_paths.version_dir("9.9.9"))
        (damaged / "kohakuterrarium" / "__init__.py").unlink()
        monkeypatch.setenv("KT_LAUNCHER_TERMINAL", "1")
        again = bootloader.prepare(["--reset-runtime"])
        assert again.done is True and again.exit_code == 0
        assert (damaged / "kohakuterrarium" / "__init__.py").is_file()
        err = capsys.readouterr().err
        assert "100.0%" in err and "9.9.9 is installed" in err

        refused = bootloader.prepare(["--install", "--feed-url", "http://example.com"])
        assert refused.done is True and refused.exit_code == 2
        # loopback over http is a local mirror: taken
        local = bootloader.prepare(["--install", "--feed-url", "http://127.0.0.1:9"])
        assert _settings.load().feed.url == "http://127.0.0.1:9"
        assert local.exit_code == 5  # nothing serves it here

    def test_first_launch_failure_surfaces_exit_code_5(self, monkeypatch, headless):
        monkeypatch.setattr(_paths, "_candidate_bundled_release_dirs", lambda: [])

        def offline(cfg, **_):
            raise FeedError("manifest fetch network error: offline")

        monkeypatch.setattr(_runner, "resolve_feed", offline)

        result = bootloader.prepare([])

        assert result.done is False
        assert result.exit_code == 5
        assert result.site_packages is None
        assert "offline" in (result.error or "")
        assert _tree.read_active_pointer() is None
        assert "offline" in (_settings.load().runtime.last_check_error or "")

    def test_caller_supplied_progress_replaces_the_splash(self, monkeypatch, headless):
        bundled = headless / "bundled-release"
        bundled.mkdir()
        _make_release_tarball(
            bundled / "kohakuterrarium-9.9.9-win-x64-py3.13.tar.gz", version="9.9.9"
        )
        monkeypatch.setattr(
            _paths, "_candidate_bundled_release_dirs", lambda: [bundled]
        )
        monkeypatch.setattr(
            bootloader,
            "run_with_splash",
            lambda *_a, **_k: pytest.fail("splash used despite a progress callback"),
        )
        seen = []

        result = bootloader.prepare(
            [], progress=lambda phase, percent, message: seen.append((phase, percent))
        )

        assert result.version == "9.9.9"
        assert seen and seen[-1][1] >= 90

    def test_bundled_release_dir_can_be_named_by_the_environment(
        self, monkeypatch, tmp_path
    ):
        named = tmp_path / "named"
        named.mkdir()
        _make_release_tarball(
            named / "kohakuterrarium-1.2.3-win-x64-py3.13.tar.gz", version="1.2.3"
        )
        monkeypatch.setenv("KT_BUNDLED_RELEASE_DIR", str(named))

        assert _paths.bundled_release_dir() == named

    def test_cli_handoff_resolves_pth_dependencies(self, monkeypatch, headless, caplog):
        bundled = headless / "bundled-release"
        bundled.mkdir()
        _make_release_tarball(
            bundled / "kohakuterrarium-9.9.9-win-x64-py3.13.tar.gz", version="9.9.9"
        )
        monkeypatch.setattr(
            _paths, "_candidate_bundled_release_dirs", lambda: [bundled]
        )
        result = bootloader.prepare([])
        release_site = result.site_packages
        launcher = Path(bootloader.__file__).parent
        shutil.copytree(
            launcher,
            release_site / "kohakuterrarium" / "launcher",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        (release_site / "dependencies.pth").write_text("extra\n", encoding="utf-8")
        extra = release_site / "extra"
        extra.mkdir()
        (extra / "kt_dep.py").write_text("VALUE = 'release'\n", encoding="utf-8")
        (release_site / "kohakuterrarium" / "cli.py").write_text(
            "import sys, kt_dep\nprint(kt_dep.VALUE, sys.argv[1:])\n",
            encoding="utf-8",
        )
        completed = []

        def run_child(command):
            output = subprocess.run(
                command, cwd=headless, capture_output=True, text=True, timeout=60
            )
            completed.append(output)
            return output.returncode

        monkeypatch.setattr(bootloader, "_hand_off", run_child)
        monkeypatch.setenv("PYTHONPATH", "")
        monkeypatch.delenv("PYTHONNOUSERSITE", raising=False)
        monkeypatch.delenv("KT_LAUNCHER_EXEC", raising=False)
        log = logging.getLogger("kt-launcher")
        monkeypatch.setattr(log, "handlers", [*log.handlers, caplog.handler])
        code = bootloader.main(["arg with spaces", "--token", "s3cret"])

        assert code == 0, completed[0].stderr
        told = "release ['arg with spaces', '--token', 's3cret']"
        assert completed[0].stdout.strip() == told
        assert "arg with spaces" in caplog.text and "s3cret" not in caplog.text

    def test_windows_waits_on_the_cli_instead_of_exec(self, monkeypatch):
        monkeypatch.setattr(bootloader, "_IS_WINDOWS", True)
        monkeypatch.setattr(
            bootloader.os,
            "execv",
            lambda *_a: pytest.fail("execv returns control to the shell on Windows"),
        )
        ran = []
        monkeypatch.setattr(
            bootloader.subprocess, "call", lambda command: ran.append(command) or 7
        )

        assert bootloader._hand_off(["python", "-m", "kohakuterrarium.cli"]) == 7
        assert ran == [["python", "-m", "kohakuterrarium.cli"]]

    def test_posix_replaces_the_process(self, monkeypatch):
        monkeypatch.setattr(bootloader, "_IS_WINDOWS", False)
        replaced = []
        monkeypatch.setattr(
            bootloader.os, "execv", lambda path, argv: replaced.append((path, argv))
        )

        bootloader._hand_off(["python", "-m", "kohakuterrarium.cli", "--help"])

        assert replaced == [
            ("python", ["python", "-m", "kohakuterrarium.cli", "--help"])
        ]

    def test_splash_demo_is_a_one_shot_mode(self, headless):
        result = bootloader.prepare(["--splash-demo"])
        assert result.done is True
        assert result.exit_code == 0
        assert result.site_packages is None


class TestBuildPythonpath:
    def test_site_then_package_deps_then_existing(self, headless, monkeypatch):
        monkeypatch.setenv("PYTHONPATH", "boot")
        version_root = headless / "versions" / "9.9.9"
        deps = [str(d) for d in _paths.scheme_site_dirs(_paths.package_deps_prefix())]
        parts = bootloader._build_pythonpath(version_root).split(os.pathsep)
        assert parts == [str(_paths.site_packages_dir(version_root)), *deps, "boot"]

    def test_without_existing_pythonpath(self, headless, monkeypatch):
        monkeypatch.delenv("PYTHONPATH", raising=False)
        version_root = headless / "versions" / "9.9.9"
        deps = [str(d) for d in _paths.scheme_site_dirs(_paths.package_deps_prefix())]
        parts = bootloader._build_pythonpath(version_root).split(os.pathsep)
        assert parts == [str(_paths.site_packages_dir(version_root)), *deps]

    def test_package_deps_listed_even_when_dir_missing(self, headless, monkeypatch):
        monkeypatch.delenv("PYTHONPATH", raising=False)
        deps = _paths.scheme_site_dirs(_paths.package_deps_prefix())
        assert not any(d.exists() for d in deps)
        parts = bootloader._build_pythonpath(headless / "v").split(os.pathsep)
        assert parts[1:] == [str(d) for d in deps]
