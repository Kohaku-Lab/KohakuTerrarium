"""The start at login of the worker of one folder."""

import json
import os
import shutil
import subprocess
import sys
from functools import partial
from pathlib import Path

import pytest
import yaml

from kohakuterrarium import launcher
from kohakuterrarium.cli.serve.config_layers import _ENV_MAP
from kohakuterrarium.hosting.at_login import keeper
from kohakuterrarium.hosting.at_login import worker
from kohakuterrarium.hosting.at_login.moved import refresh_starts
from kohakuterrarium.hosting.at_login.server import ServerStart
from kohakuterrarium.hosting.at_login.worker import (
    LoginStart,
    installed,
    installed_from,
)
from kohakuterrarium.launcher.paths import (
    site_packages_dir,
    terminal_dir,
    version_dir,
)
from kohakuterrarium.launcher.runtimes import make_current
from kohakuterrarium.launcher.tree_ops import write_active_pointer
from kohakuterrarium.utils.process.stop_event import StopEvent
from tests.helpers.system.installer import run_installer
from tests.helpers.system.login_starts import SYSTEMS, use_system
from tests.helpers.waiting import wait_until_sync

SETTINGS = {"host_url": "ws://h", "host_token": "s3cret-token", "client_name": "gpu"}


@pytest.fixture(params=sorted(SYSTEMS))
def system(request, monkeypatch):
    return use_system(monkeypatch, request.param)


def _order(start: LoginStart) -> dict:
    return json.loads((start.files / keeper.ORDER).read_text(encoding="utf-8"))


def test_each_folder_has_its_own_entry(system, tmp_path):
    one, two = LoginStart(tmp_path / "工作 區"), LoginStart(tmp_path / "two")
    assert not one.is_on()
    one.on(SETTINGS, {})
    two.on(SETTINGS, {})
    assert {start.name for start in installed()} == {one.name, two.name}
    program, script = system.read(one.name)
    assert Path(program).is_file()
    assert Path(script) == one.home / "at-login" / "keeper.py"
    assert LoginStart(tmp_path / "two" / ".." / "工作 區").is_on()

    one.off()
    one.off()
    assert system.names() == [two.name]
    assert not (one.files / keeper.ORDER).exists()
    assert one.settings() == SETTINGS


NAMES = {LoginStart: "KohakuTerrarium worker.exe", ServerStart: "KohakuTerrarium.exe"}


@pytest.mark.parametrize("kind", NAMES)
def test_the_startup_apps_of_windows_name_what_starts(
    system, tmp_path, monkeypatch, kind
):
    python, plain, named = (
        tmp_path / name for name in ("python.exe", "pythonw.exe", NAMES[kind])
    )
    monkeypatch.setenv("KT_PYTHON", str(python))
    start = kind(tmp_path / "w")
    for made in (python, plain, named):
        made.touch()
        start.on((), {}) if kind is ServerStart else start.on(SETTINGS, {})
        assert system.read(start.name)[0] == str(made)


@pytest.mark.parametrize("kind", NAMES)
def test_an_install_in_a_venv_gets_the_name_at_the_next_write(
    system, tmp_path, monkeypatch, kind
):
    venv = tmp_path / "venv"
    (venv / "Scripts").mkdir(parents=True)
    for name in ("python.exe", "pythonw.exe"):
        (venv / "Scripts" / name).write_text(name, encoding="utf-8")
    base = tmp_path / "python 3"
    base.mkdir()
    (venv / "pyvenv.cfg").write_text(f"home = {base}\nx = 1\n", encoding="utf-8")
    monkeypatch.setenv("KT_PYTHON", str(venv / "Scripts" / "python.exe"))
    start = kind(tmp_path / "w")
    switch_on = partial(start.on, () if kind is ServerStart else SETTINGS, {})
    switch_on()
    named = start.files / NAMES[kind]
    keeper_script = system.read(start.name)[1]
    system.write(start.name, [str(venv / "Scripts" / "pythonw.exe"), keeper_script])
    assert start.is_on() and start.missing() == ""

    switch_on()
    assert system.read(start.name) == [str(named), keeper_script]
    assert named.read_text(encoding="utf-8") == "pythonw.exe"
    assert start.missing() == ""
    # The entry lies outside of the install, which it still belongs to.
    assert [one.name for one in installed_from([venv], kind)] == [start.name]
    base.rmdir()
    assert start.missing() == str(base)
    base.mkdir()
    shutil.rmtree(venv)
    assert start.missing() == str(venv / "Scripts" / "python.exe")


@pytest.mark.parametrize("kind", NAMES)
def test_a_start_goes_over_to_the_kt_that_took_the_place_of_its_own(
    system, tmp_path, monkeypatch, kind
):
    """It names a Python that the other Windows installer removed: nothing starts."""
    before, now = tmp_path / "before" / "python.exe", tmp_path / "now" / "python.exe"
    for python in (before, now):
        python.parent.mkdir()
        python.touch()
    monkeypatch.setenv("KT_PYTHON", str(before))
    start = kind(tmp_path / "w")
    given = {"KT_CONFIG_DIR": str(tmp_path)}
    (
        start.on(["--port", "9000"], given)
        if kind is ServerStart
        else start.on(SETTINGS, given)
    )
    words = start.order()["command"][1:]
    monkeypatch.setenv("KT_PYTHON", str(now))
    assert refresh_starts() == [] and start.programs()[-1] == str(before)

    before.unlink()
    assert refresh_starts() == [start.title]
    assert start.programs() == [str(now)] * 2 and start.missing() == ""
    assert start.order()["command"][1:] == words
    assert start.order()["env"]["KT_CONFIG_DIR"] == str(tmp_path)
    assert refresh_starts() == []


def test_a_start_goes_over_to_the_newer_runtime_of_the_same_install(
    system, tmp_path, monkeypatch
):
    """The older one is still there, but is deleted as soon as nothing runs from it."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    pythons = [terminal_dir() / name / "python" / "python.exe" for name in ("a", "b")]
    for python in pythons:
        (python.parents[1] / "bootstrap").mkdir(parents=True)
        python.parent.mkdir()
        python.touch()
    start = ServerStart(tmp_path / "w")
    for python in pythons:
        monkeypatch.setenv("KT_PYTHON", str(python))
        monkeypatch.setenv("KT_BOOTSTRAP_DIR", str(python.parents[1] / "bootstrap"))
        monkeypatch.setattr(sys, "executable", str(python))
        make_current()
        if python == pythons[0]:
            start.on(["--port", "9000"], {})
    assert start.programs() == [str(pythons[0])] * 2
    assert refresh_starts() == [start.title]
    assert start.programs() == [str(pythons[1])] * 2
    assert start.options() == ["--port", "9000"]
    assert start.order()["env"]["KT_BOOTSTRAP_DIR"].endswith("bootstrap")
    assert str(pythons[0].parents[1]) not in json.dumps(start.order())
    assert refresh_starts() == []


def test_the_token_is_in_the_settings_file_alone(system, tmp_path, login_registry):
    home = tmp_path / "w"
    home.mkdir()
    (home / "client.yaml").write_text("mine: 1\nhost_url: ws://old\n", encoding="utf-8")
    start = LoginStart(home)
    assert start.worker == "w"
    start.on(SETTINGS, {"KT_HOST_TOKEN": "s3cret-token"})
    assert start.worker == "gpu"
    kept = yaml.safe_load((home / "client.yaml").read_text(encoding="utf-8"))
    assert kept == {"mine": 1, **SETTINGS}
    if os.name == "posix":
        assert (home / "client.yaml").stat().st_mode & 0o077 == 0
    holders = [
        path.name
        for path in tmp_path.rglob("*")
        if path.is_file() and b"s3cret-token" in path.read_bytes()
    ]
    assert holders == ["client.yaml"]
    assert "s3cret-token" not in repr(login_registry.keys)


def test_a_missing_file_is_named(system, tmp_path):
    start = LoginStart(tmp_path)
    start.on(SETTINGS, {})
    assert start.missing() == ""
    gone = str(tmp_path / "old kt" / "python")
    system.write(start.name, [gone, system.read(start.name)[1]])
    assert start.missing() == gone
    start.on(SETTINGS, {})
    assert start.missing() == ""


def test_the_folder_alone_decides_about_the_worker():
    named = {*_ENV_MAP["client"], "KT_CONFIG_FILE"} - {"KT_CONFIG_DIR"}
    assert set(worker.SETTING_NAMES) == named


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    """A runtime with releases 1 and 2, as the installers lay it out."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "kt"))
    for version in ("1.0.0", "2.0.0"):
        package = site_packages_dir(version_dir(version)) / "kohakuterrarium"
        shutil.copytree(
            Path(launcher.__file__).parent,
            package / "launcher",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        (package / "__init__.py").touch()
        (package / "cli.py").write_text(
            f"import sys\nprint('release {version}', *sys.argv[1:3])\nsys.exit(1)\n",
            encoding="utf-8",
        )
    write_active_pointer("1.0.0")
    monkeypatch.setenv("KT_PYTHON", worker.python_command()[0])
    monkeypatch.setenv("KT_BOOTSTRAP_DIR", str(Path(keeper.__file__).parents[3]))
    # What the launcher leaves in the environment of the KT it started.
    monkeypatch.setenv("KT_LAUNCHER_EXEC", "1")
    old = site_packages_dir(version_dir("1.0.0"))
    monkeypatch.setenv("PYTHONPATH", str(old))
    return tmp_path / "kt"


def test_an_updated_app_starts_its_new_release(system, tmp_path, runtime):
    start = LoginStart(tmp_path / "w")
    start.on(SETTINGS, os.environ)
    assert "1.0.0" not in json.dumps(_order(start))

    waits = []

    def update(seconds):
        waits.append(seconds)
        write_active_pointer("2.0.0")
        if len(waits) == 2:
            (start.files / keeper.ORDER).unlink()

    keeper.keep(start.files, sleep=update)
    told = [
        line
        for line in start.log.read_text(encoding="utf-8").splitlines()
        if line.startswith("release")
    ]
    assert told == [f"release {v} lab-client --home-dir" for v in ("1.0.0", "2.0.0")]


def test_a_launcher_without_its_own_python_pins_no_release(
    system, tmp_path, runtime, monkeypatch
):
    monkeypatch.delenv("KT_BOOTSTRAP_DIR")
    start = LoginStart(tmp_path / "w")
    start.on(SETTINGS, os.environ)
    assert "1.0.0" not in json.dumps(_order(start))


def test_the_workers_of_one_install_are_found(system, tmp_path):
    inside, outside = LoginStart(tmp_path / "a"), LoginStart(tmp_path / "b")
    runtime = tmp_path / "runtime"
    for start, folder in ((inside, runtime), (outside, tmp_path / "runtime2")):
        start.on(SETTINGS, {})
        system.write(start.name, [str(folder / "python"), system.read(start.name)[1]])
    assert [start.name for start in installed_from([runtime])] == [inside.name]


WORKS = """
import sys, threading
from pathlib import Path
from kohakuterrarium.hosting.at_login.here import RunningHere, ends_when_asked, set_worker

home, asked = Path(sys.argv[1]), threading.Event()
set_worker(RunningHere(home, {}))
ends_when_asked(asked.set)
(home / "works").touch()
asked.wait()
if sys.argv[2] == "saves":
    (home / "saved").touch()
else:
    threading.Event().wait()
"""


@pytest.mark.skipif(sys.platform != "win32", reason="others have a signal for it")
@pytest.mark.parametrize("way", ["saves", "hangs"])
@pytest.mark.parametrize("by", ["kt", "setup"])
def test_a_worker_of_a_login_saves_before_it_ends(way, by, tmp_path, monkeypatch):
    """Ended by force, its turns would wait for the user after each update."""
    monkeypatch.setattr(worker, "END_SECONDS", 3.0)
    start = LoginStart(tmp_path / "a worker")
    start.files.mkdir(parents=True)
    shutil.copyfile(keeper.__file__, start.files / "keeper.py")
    command = [sys.executable, "-c", WORKS, str(start.home), way]
    order = {"command": command, "env": {}, "without": []}
    start.order_file.write_text(json.dumps(order), encoding="utf-8")
    kept = subprocess.Popen([sys.executable, start.files / "keeper.py"])
    try:
        wait_until_sync((start.home / "works").exists, what="the worker", timeout=60)
        if by == "kt":
            assert start.stop()
        else:
            env = {"KT_WORKERS_FILE": str(tmp_path / "workers.txt")}
            code = (
                "function Get-Keepers { Get-CimInstance Win32_Process -Filter "
                f"'ParentProcessId = {os.getpid()}' | Where-Object CommandLine -match "
                "'keeper\\.py' }\n"
                "function Wait-Process($Id, $Timeout, $ErrorAction) { "
                "Microsoft.PowerShell.Management\\Wait-Process -Id $Id -Timeout 3 "
                "-ErrorAction SilentlyContinue }\nStop-Workers"
            )
            run_installer(code, tmp_path, **env)
            assert "keeper.py" in (tmp_path / "workers.txt").read_text("utf-16")
        kept.wait(20)
    finally:
        kept.kill()
    assert (start.home / "saved").exists() is (way == "saves")


@pytest.mark.skipif(sys.platform != "win32", reason="the installer of Windows")
@pytest.mark.parametrize("folder", ["kt", "a folder"])
@pytest.mark.parametrize("program", ["C:\\kt\\worker.exe", "C:\\Program Files\\w.exe"])
def test_an_installer_asks_the_worker_behind_every_command_line(
    program, folder, tmp_path
):
    """One it cannot find is ended by force, and its creatures stay interrupted."""
    files = tmp_path / folder / "at-login"
    files.mkdir(parents=True)
    event = StopEvent()
    (files / "stop-event").write_text(event.name, encoding="utf-8")
    line = subprocess.list2cmdline([program, str(files / "keeper.py")])
    assert run_installer("Test-Asked $env:KT_CASE", tmp_path, KT_CASE=line).split() == [
        "True"
    ]
    event.wait()
