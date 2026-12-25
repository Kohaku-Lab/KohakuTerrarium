"""Which program runs a command: the system's on Android, that of Git on Windows."""

from pathlib import Path

import pytest

from kohakuterrarium.builtins.tools.bash import bash as bash_tool
from kohakuterrarium.builtins.tools.bash import windows as bash_windows

SYSTEM = Path("/system/bin/sh")


@pytest.fixture
def machine(monkeypatch):
    """A machine on which only the files named here exist besides the real ones."""
    for shell in ("SHELL", "BASH", "SH", "ZSH"):
        monkeypatch.delenv(f"KT_{shell}_PATH", raising=False)
    monkeypatch.delenv("KT_PROFILE", raising=False)
    monkeypatch.delenv("KT_SANDBOX_BIN_DIR", raising=False)
    real, there = Path.is_file, {SYSTEM: False}
    monkeypatch.setattr(
        Path, "is_file", lambda path: there[path] if path in there else real(path)
    )
    return there


@pytest.mark.parametrize("shell", ["bash", "sh", "zsh"])
def test_android_uses_the_bash_of_the_app_its_own_shell_or_busybox(
    machine, monkeypatch, tmp_path, shell
):
    monkeypatch.setenv("KT_PROFILE", "mobile")
    monkeypatch.setenv("KT_SANDBOX_BIN_DIR", str(tmp_path))
    brought = {}
    monkeypatch.setattr(bash_tool.shutil, "which", brought.get)
    bundled = tmp_path / "libbusybox.so"
    bundled.write_bytes(b"#!fake\n")
    assert bash_tool._resolve_shell_executable(shell) == str(bundled)
    machine[SYSTEM] = True
    assert bash_tool._resolve_shell_executable(shell) == str(SYSTEM)
    brought["bash"] = "/app/programs/bin/bash"
    program = brought["bash"] if shell == "bash" else str(SYSTEM)
    assert bash_tool._resolve_shell_executable(shell) == program


def test_elsewhere_the_users_choice_counts(machine, monkeypatch, tmp_path):
    machine[SYSTEM] = True
    chosen = tmp_path / "myshell"
    chosen.write_bytes(b"")
    monkeypatch.setenv("KT_SHELL_PATH", str(chosen))
    assert bash_tool._resolve_shell_executable("bash") == str(chosen)


def test_windows_takes_the_bash_beside_git(machine, monkeypatch, tmp_path):
    """And not the one of WSL, which the search path has first."""
    git = tmp_path / "Git" / "cmd" / "git.exe"
    ours = tmp_path / "Git" / "bin" / "bash.exe"
    ours.parent.mkdir(parents=True)
    ours.touch()
    found = {"git": str(git), "bash": r"C:\Windows\system32\bash.exe"}
    monkeypatch.setattr(bash_windows.shutil, "which", found.get)
    monkeypatch.setattr(bash_tool.sys, "platform", "win32")
    assert bash_tool._resolve_shell_executable("bash") == str(ours)
