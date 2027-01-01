"""The bootloader: a release in place, then the framework started from it.

No window toolkit is there, so the first start shows no splash; the rest is the
real launcher against a config folder of its own.
"""

import _thread
import logging
import os
import shutil
import subprocess
import sys
import threading
import types
from pathlib import Path

import pytest

from kohakuterrarium.hosting.installs.shims import (
    SHIM_SUBCOMMANDS,
    apply_plan,
    build_plan,
)
from kohakuterrarium.launcher import (
    bootloader,
    paths,
    settings,
    tree_ops,
    update_runner,
)
from kohakuterrarium.launcher.feeds import FeedError


@pytest.fixture(autouse=True)
def headless(monkeypatch, cfg_home):
    monkeypatch.setitem(sys.modules, "webview", None)
    monkeypatch.setitem(sys.modules, "tkinter", None)
    # The last frame of the splash stays for a moment.
    monkeypatch.setattr(bootloader, "time", types.SimpleNamespace(sleep=lambda s: None))


@pytest.fixture
def offline(monkeypatch):
    def resolve(_cfg, **_kwargs):
        raise FeedError("manifest fetch network error: offline")

    monkeypatch.setattr(update_runner, "resolve_feed", resolve)


def test_the_first_start_installs_the_shipped_release_and_the_next_reuses_it(ship):
    ship("9.9.9")
    for _ in range(2):
        result = bootloader.prepare([])
        assert not result.done and result.exit_code == 0 and result.error is None
        assert result.version == "9.9.9"
        site = paths.version_dir("9.9.9") / "site-packages"
        assert result.site_packages == site
        assert (site / "kohakuterrarium" / "__init__.py").is_file()
    assert settings.load().runtime.active_version == "9.9.9"


def test_a_start_takes_over_a_newer_shipped_release(ship):
    ship("9.9.9")
    bootloader.prepare([])
    ship("10.0.0")
    assert bootloader.prepare([]).version == "10.0.0"


def test_a_first_start_with_nothing_to_install_tells_why(offline):
    result = bootloader.prepare([])
    assert not result.done and result.exit_code == 5
    assert result.site_packages is None
    assert "offline" in result.error
    assert "offline" in settings.load().runtime.last_check_error
    assert tree_ops.read_active_pointer() is None


def test_install_mode_installs_with_text_progress_and_exits(
    ship, offline, capsys, monkeypatch
):
    """``--install`` is what the one-line installers call."""
    ship("9.9.9")
    result = bootloader.prepare(["--install", "--channel", "nightly"])
    assert result.done and result.exit_code == 0
    assert tree_ops.read_active_pointer().version == "9.9.9"
    assert settings.load().channel == "nightly"
    err = capsys.readouterr().err
    assert "95.0%" in err and err.count("9.9.9 is installed") == 1

    # A release that lost a file is put in place again.
    core = paths.site_packages_dir(paths.version_dir("9.9.9")) / "kohakuterrarium"
    (core / "__init__.py").unlink()
    monkeypatch.setenv("KT_LAUNCHER_TERMINAL", "1")
    again = bootloader.prepare(["--reset-runtime"])
    assert again.done and again.exit_code == 0
    assert (core / "__init__.py").is_file()
    err = capsys.readouterr().err
    assert "95.0%" in err and err.count("9.9.9 is installed") == 1

    refused = bootloader.prepare(["--install", "--feed-url", "http://example.com"])
    assert refused.done and refused.exit_code == 2
    # A mirror on this machine may be plain http; nothing answers there.
    local = bootloader.prepare(["--install", "--feed-url", "http://127.0.0.1:9"])
    assert settings.load().feed.url == "http://127.0.0.1:9"
    assert local.exit_code == 5


def test_progress_of_the_caller_replaces_the_splash(ship, monkeypatch):
    ship("9.9.9")
    monkeypatch.setattr(
        bootloader, "run_with_splash", lambda *_a, **_k: pytest.fail("splash shown")
    )
    seen = []
    result = bootloader.prepare([], progress=lambda *frame: seen.append(frame[1]))
    assert result.version == "9.9.9" and seen[-1] == 100


@pytest.mark.parametrize("inherited", ["", "boot"])
def test_the_command_runs_on_the_release_and_what_it_ships(
    ship, monkeypatch, caplog, tmp_path, inherited
):
    ship("9.9.9")
    site = bootloader.prepare([]).site_packages
    package = site / "kohakuterrarium"
    caches = shutil.ignore_patterns("__pycache__")
    source = Path(bootloader.__file__).parent
    shutil.copytree(source, package / "launcher", ignore=caches)
    (site / "dependencies.pth").write_text("extra\n", encoding="utf-8")
    (site / "extra").mkdir()
    (site / "extra" / "kt_dep.py").write_text("VALUE = 'release'\n", encoding="utf-8")
    (package / "cli.py").write_text(
        "import sys, kt_dep\nprint(kt_dep.VALUE, sys.argv[1:])\n", encoding="utf-8"
    )
    completed = []

    def run_child(command):
        completed.append(
            subprocess.run(
                command, cwd=tmp_path, capture_output=True, text=True, timeout=60
            )
        )
        return completed[0].returncode

    monkeypatch.setattr(bootloader, "_hand_off", run_child)
    monkeypatch.setenv("PYTHONPATH", inherited)
    log = logging.getLogger("kt-launcher")
    monkeypatch.setattr(log, "handlers", [*log.handlers, caplog.handler])
    code = bootloader.main(["arg with spaces", "--token", "s3cret"])

    assert code == 0, completed[0].stderr
    told = "release ['arg with spaces', '--token', 's3cret']"
    assert completed[0].stdout.strip() == told
    assert "arg with spaces" in caplog.text and "s3cret" not in caplog.text
    # An empty entry would put the current folder on the import path.
    dependencies = paths.scheme_site_dirs(paths.package_deps_prefix())
    expected = [str(site), *map(str, dependencies), *filter(None, [inherited])]
    assert os.environ["PYTHONPATH"].split(os.pathsep) == expected


def test_the_commands_of_an_older_version_are_written_anew_at_their_first_start(
    ship, monkeypatch, tmp_path
):
    """An update brings a release and the launcher; ``kt`` itself stays the file it was."""
    ship("9.9.9")
    site = bootloader.prepare([]).site_packages
    shutil.rmtree(site / "kohakuterrarium")
    source = Path(bootloader.__file__).parents[2]
    (site / "kt.pth").write_text(f"{source}\n", encoding="utf-8")
    for name in ("LOCALAPPDATA", "HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path / "home"))
    monkeypatch.setenv("KT_PYTHON", sys.executable)
    monkeypatch.setenv("KT_BOOTSTRAP_DIR", str(tmp_path / "bootstrap"))
    monkeypatch.setenv("KT_LAUNCHER_TERMINAL", "1")
    plan = build_plan()
    apply_plan(plan)
    texts = [item.dest.read_text(encoding="utf-8") for item in plan.items]
    for item, text in zip(plan.items, texts):
        item.dest.write_text(text.replace(" -P -m ", " -m "), encoding="utf-8")
    monkeypatch.setattr(bootloader, "_hand_off", lambda line: subprocess.call(line))

    assert bootloader.main(["--version"]) == 0
    assert len(texts) == len(SHIM_SUBCOMMANDS) and " -P -m " in texts[0]
    assert [one.dest.read_text(encoding="utf-8") for one in plan.items] == texts


@pytest.mark.parametrize("windows", [True, False])
def test_only_windows_waits_for_the_command(monkeypatch, windows):
    """``execv`` on Windows returns to the shell before the command ends."""
    ran = []
    command = [sys.executable, "-c", "raise SystemExit(3)"]
    monkeypatch.setattr(bootloader, "_IS_WINDOWS", windows)
    monkeypatch.setattr(os, "execv", lambda path, argv: ran.append(argv))
    assert bootloader._hand_off(command) == (3 if windows else 0)
    assert ran == ([] if windows else [command])


@pytest.mark.skipif(sys.platform != "win32", reason="elsewhere exec replaces it")
def test_ctrl_c_is_for_the_command_alone(monkeypatch):
    """The launcher ends with the code of the command, not with a traceback."""
    popen = subprocess.Popen

    def press(child):
        _thread.interrupt_main()
        child.stdin.close()

    def started(command):
        child = popen(command, stdin=subprocess.PIPE)
        threading.Timer(0.1, press, [child]).start()
        return child

    monkeypatch.setattr(subprocess, "Popen", started)
    code = "import sys; sys.stdin.read(); raise SystemExit(3)"
    assert bootloader._hand_off([sys.executable, "-c", code]) == 3
