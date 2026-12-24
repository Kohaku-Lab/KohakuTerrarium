"""``kt self-uninstall`` and the PATH of the user."""

import argparse
import os
from pathlib import Path

import pytest

from kohakuterrarium.cli import self_uninstall
from kohakuterrarium.cli.shims import build_plan
from kohakuterrarium.launcher.package_install import PackageInstall
from kohakuterrarium.utils import user_path


def _uninstall(monkeypatch, tmp_path) -> int:
    runtime = tmp_path / "runtime"
    runtime.mkdir(exist_ok=True)
    monkeypatch.setattr(self_uninstall, "_targets", lambda _purge: [runtime])
    monkeypatch.setattr(self_uninstall, "_remove_later", lambda _paths: None)
    return self_uninstall.self_uninstall_cli(argparse.Namespace(purge=False, yes=True))


def _here(monkeypatch, tmp_path) -> Path:
    """The folder of the wrappers, inside the test's own home."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(user_path, "profile_path", lambda: tmp_path / ".profile")
    return build_plan().target_dir


def test_the_folder_of_the_commands_leaves_the_path(monkeypatch, tmp_path, capsys):
    folder = _here(monkeypatch, tmp_path)
    other = tmp_path / "other"
    user_path.add_to_user_path(folder)
    assert user_path.is_on_user_path(folder)
    before = user_path._read_registry_path() if os.name == "nt" else ""

    assert _uninstall(monkeypatch, tmp_path) == 0

    assert not user_path.is_on_user_path(folder)
    assert f"removed {folder} from your PATH" in capsys.readouterr().out
    if os.name == "nt":
        assert before.split(";") == [r"C:\Tools", str(folder)]
        assert user_path._read_registry_path() == r"C:\Tools"
    assert not user_path.is_on_user_path(other)


def test_a_path_without_the_folder_is_not_written(monkeypatch, tmp_path, capsys):
    _here(monkeypatch, tmp_path)
    written = []
    monkeypatch.setattr(user_path, "_write_registry_path", written.append)
    assert _uninstall(monkeypatch, tmp_path) == 0
    assert written == [] and not (tmp_path / ".profile").exists()
    assert "PATH" not in capsys.readouterr().out


def test_a_path_that_cannot_be_changed_does_not_stop_the_rest(
    monkeypatch, tmp_path, capsys
):
    folder = _here(monkeypatch, tmp_path)
    user_path.add_to_user_path(folder)

    def refuse(_folder):
        raise PermissionError("denied")

    monkeypatch.setattr(self_uninstall, "remove_from_user_path", refuse)
    assert _uninstall(monkeypatch, tmp_path) == 0
    out = capsys.readouterr().out
    assert f"{folder} is still on your PATH: denied" in out
    assert "pip uninstall kohakuterrarium" in out


@pytest.mark.parametrize("package", [None, "apt"])
def test_all_data_stays_while_the_server_that_uses_it_does_not_end(
    monkeypatch, tmp_path, package
):
    """Deleted under a running server, the folder would come back half empty."""
    _here(monkeypatch, tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    (home / "web.json").write_text('{"python": "/usr/bin/python3"}', encoding="utf-8")
    if package:
        package = PackageInstall(package, "kt", tmp_path / "lib")
    monkeypatch.setattr(self_uninstall, "package_install", lambda: package)
    monkeypatch.setattr(self_uninstall, "config_home", lambda: home)
    monkeypatch.setattr(self_uninstall, "state_path", lambda: home / "web.json")
    monkeypatch.setattr(self_uninstall, "serve_stop_cli", lambda _args: 1)
    order = argparse.Namespace(purge=True, yes=True)
    assert self_uninstall.self_uninstall_cli(order) == 1
    assert (home / "web.json").exists()
