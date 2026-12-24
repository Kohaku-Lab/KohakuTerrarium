"""The entries that Windows, macOS and Linux start at a login."""

import ctypes
import os
import plistlib
import sys
from pathlib import Path

import pytest

from kohakuterrarium.serving.at_login.entries import (
    PREFIX,
    LaunchAgents,
    RunKey,
    UserUnits,
)

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
COMMAND = [r"C:\Program Files\KT\pythonw.exe", r"D:\工作 區\at-login\keeper.py"]


def test_the_run_key_holds_the_quoted_command(login_registry):
    login_registry.keys[RUN] = {"OneDrive": ("onedrive.exe", 1)}
    key = RunKey()
    assert key.read(PREFIX + "a") is None
    key.write(PREFIX + "a", COMMAND)
    key.write(PREFIX + "b", COMMAND)
    assert login_registry.keys[RUN][PREFIX + "a"] == (
        '"C:\\Program Files\\KT\\pythonw.exe" "D:\\工作 區\\at-login\\keeper.py"',
        login_registry.REG_SZ,
    )
    assert key.read(PREFIX + "a") == COMMAND
    assert key.names() == [PREFIX + "a", PREFIX + "b"]
    key.remove(PREFIX + "a")
    key.remove(PREFIX + "a")
    assert sorted(login_registry.keys[RUN]) == ["OneDrive", PREFIX + "b"]


@pytest.mark.skipif(sys.platform != "win32", reason="how Windows splits a command")
def test_windows_reads_the_same_command(login_registry):
    RunKey().write(PREFIX + "a", COMMAND)
    line, _ = login_registry.keys[RUN][PREFIX + "a"]
    split = ctypes.windll.shell32.CommandLineToArgvW
    split.restype = ctypes.POINTER(ctypes.c_wchar_p)
    count = ctypes.c_int()
    parts = split(ctypes.c_wchar_p(line), ctypes.byref(count))
    assert parts[: count.value] == COMMAND


def test_a_command_windows_would_ignore_is_not_written(login_registry):
    with pytest.raises(OSError, match="260 characters"):
        RunKey().write(PREFIX + "a", ["python", "x" * 260])
    assert login_registry.keys == {}


@pytest.mark.parametrize("first, off", [(2, False), (3, True), (6, False), (7, True)])
def test_the_startup_apps_of_windows_are_heard(login_registry, first, off):
    assert not RunKey().switched_off("a")
    login_registry.keys[APPROVED] = {"a": (bytes([first]) + bytes(11), 3)}
    assert RunKey().switched_off("a") is off
    RunKey().write("a", COMMAND)
    assert not RunKey().switched_off("a")


def test_a_launch_agent_starts_at_login_and_after_a_failure():
    agents, name = LaunchAgents(), PREFIX + "a"
    command = ["/opt/kt 1/bin/python", "/Users/me/工作 區/at-login/keeper.py"]
    assert agents.read(name) is None and agents.names() == []
    agents.write(name, command)
    folder = Path.home() / "Library" / "LaunchAgents"
    (folder / "other.plist").write_bytes(b"")
    path = folder / f"{name}.plist"
    assert path.read_bytes().startswith(b"<?xml")
    assert plistlib.loads(path.read_bytes()) == {
        "Label": name,
        "ProgramArguments": command,
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},
    }
    assert agents.read(name) == command and agents.names() == [name]
    agents.remove(name)
    assert [file.name for file in folder.iterdir()] == ["other.plist"]


@pytest.mark.skipif(os.name != "posix", reason="systemd wants a link")
def test_a_unit_of_the_user_starts_at_login():
    units, name = UserUnits(), PREFIX + "a"
    command = ["/opt/kt 1/bin/python", '/home/me/100% "工作"\\$HOME/keeper.py']
    assert units.read(name) is None and units.names() == []
    units.write(name, command)
    folder = Path.home() / ".config" / "systemd" / "user"
    (folder / "other.service").touch()
    assert units.read(name) == command and units.names() == [name]
    assert (
        'ExecStart="/opt/kt 1/bin/python" '
        '"/home/me/100%% \\"工作\\"\\\\$$HOME/keeper.py"\n'
    ) in (folder / f"{name}.service").read_text(encoding="utf-8")

    link = folder / "default.target.wants" / f"{name}.service"
    assert link.resolve() == (folder / f"{name}.service").resolve()
    assert not units.switched_off(name)
    link.unlink()
    assert units.switched_off(name)
    units.write(name, command)
    assert not units.switched_off(name)
    units.remove(name)
    units.remove(name)
    assert [file.name for file in folder.rglob("*.service")] == ["other.service"]
