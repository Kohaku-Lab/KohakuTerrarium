"""The start at login of the worker of one folder."""

import json
import os
import shutil
from pathlib import Path

import pytest
import yaml

from kohakuterrarium import launcher
from kohakuterrarium.cli._config_layers import _ENV_MAP
from kohakuterrarium.launcher.paths import site_packages_dir, version_dir
from kohakuterrarium.launcher.tree_ops import write_active_pointer
from kohakuterrarium.serving.at_login import keeper, worker
from kohakuterrarium.serving.at_login.worker import (
    LoginStart,
    installed,
    installed_from,
)
from tests.helpers.login_starts import SYSTEMS, use_system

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
    assert Path(program).stem.startswith("python")
    assert Path(script) == one.home / "at-login" / "keeper.py"
    assert LoginStart(tmp_path / "two" / ".." / "工作 區").is_on()

    one.off()
    one.off()
    assert system.names() == [two.name]
    assert not (one.files / keeper.ORDER).exists()
    assert one.settings() == SETTINGS


def test_the_startup_apps_of_windows_name_a_worker(system, tmp_path, monkeypatch):
    python, plain, named = (
        tmp_path / name for name in ("python.exe", *reversed(worker.WINDOWLESS))
    )
    monkeypatch.setenv("KT_PYTHON", str(python))
    start = LoginStart(tmp_path / "w")
    for made in (python, plain, named):
        made.touch()
        start.on(SETTINGS, {})
        assert system.read(start.name)[0] == str(made)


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
        shutil.copytree(Path(launcher.__file__).parent, package / "launcher")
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
