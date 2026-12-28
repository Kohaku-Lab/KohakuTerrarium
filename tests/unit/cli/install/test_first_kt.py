"""``kt shims check``: somebody with an older KT installs this one and types ``kt``.

The shells and their start files are real; what they find are files as pip, uv and others
lay them.
"""

import os
import shutil
import stat
import sys
from pathlib import Path

import pytest

from kohakuterrarium.cli.install.shims import check_first
from kohakuterrarium.hosting.installs import new_terminal
from kohakuterrarium.hosting.installs.shims import apply_plan, build_plan, shim_path

posix = pytest.mark.skipif(sys.platform == "win32", reason="shells of Linux and macOS")
OURS, OLD = 'export PATH="{ours}:$PATH"\n', 'export PATH="{old}:$PATH"\n'


def _file(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def _old_kt(root: Path) -> Path:
    """The ``bin`` of an environment that has KT 2.2.7 from pip."""
    python = _file(root / "bin/python3.12", "")
    _file(root / "bin/kt", f"#!{python}\nimport sys\n")
    _file(root / "lib/python3.12/site-packages/kohakuterrarium-2.2.7.dist-info/x", "")
    return root / "bin"


@pytest.fixture
def kt(tmp_path, monkeypatch) -> Path:
    """The ``kt`` of this KT, with the shell of the user a bash on Linux."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("SHELL", shutil.which("bash") or "")
    for name in ("VIRTUAL_ENV", "CONDA_PREFIX", "SSH_CONNECTION", "WSL_DISTRO_NAME"):
        monkeypatch.delenv(name, raising=False)
    apply_plan(build_plan(runtime=(sys.executable, str(tmp_path / "bootstrap"))))
    return shim_path(build_plan(), "kt")


@posix
@pytest.mark.parametrize(
    ("start_file", "told"),
    [
        (OURS + OLD, True),
        (OLD + OURS, False),
        (OURS + OLD + "alias kt=ls\necho hello\ntrap 'echo bye' EXIT\n", True),
        # it does not answer in time: what is known without it
        (OLD + OURS + "sleep 60\n", True),
    ],
    ids=["conda after us", "conda before us", "noise", "hangs"],
)
def test_the_start_file_decides_which_kt_a_new_terminal_runs(
    kt, tmp_path, monkeypatch, capfd, start_file, told
):
    old = _old_kt(tmp_path / "miniconda3")
    text = start_file.format(ours=kt.parent, old=old)
    for name in (".bashrc", ".bash_profile"):  # macOS reads the second
        _file(Path.home() / name, text)
    if "sleep" in text:
        monkeypatch.setattr(new_terminal, "WAIT_SECONDS", 0.5)
    monkeypatch.setenv("PATH", f"{old}:{kt.parent}:/usr/bin:/bin")
    assert check_first() == (3 if told else 0)
    said = capfd.readouterr().err.splitlines()
    assert said == [] if not told else said[0].endswith(f" {old}/kt (2.2.7)")
    if told:
        assert f"    {old}/python3.12 -m pip uninstall kohakuterrarium" in said
        assert said[-1] == f"    {kt}"


@posix
def test_an_environment_active_here_is_not_there_in_a_new_terminal(
    kt, tmp_path, monkeypatch
):
    active = _old_kt(tmp_path / "venv")
    monkeypatch.setenv("PATH", f"{active}:{kt.parent}:/usr/bin:/bin")
    assert check_first() == 3
    monkeypatch.setenv("VIRTUAL_ENV", str(active.parent))
    assert check_first() == 0


def _uv_tool(root):
    _file(root / "uv-receipt.toml", "")
    return "uv tool uninstall kohakuterrarium"


def _pipx(root):
    _file(root / "pipx_metadata.json", "{}")
    return "pipx uninstall kohakuterrarium"


def _system(root):
    _file(root / "lib/python3.12/EXTERNALLY-MANAGED", "")
    python = root / "bin/python3.12"
    return f"{python} -m pip uninstall --break-system-packages kohakuterrarium"


def _moved(root):
    (root / "bin/python3.12").unlink()
    return f'rm "{root}/bin/kt"'


def _not_kt(root):
    _file(root / "bin/kt", "#!/bin/sh\n")
    return ""


@posix
@pytest.mark.parametrize("lay", [_uv_tool, _pipx, _system, _moved, _not_kt])
def test_the_command_that_settles_it_fits_how_the_other_one_came(
    kt, tmp_path, monkeypatch, capfd, lay
):
    root = _old_kt(tmp_path / "other").parent
    removal = lay(root)
    monkeypatch.setenv("SHELL", "")
    monkeypatch.setenv("PATH", f"{root}/bin:{kt.parent}")
    assert check_first() == 3
    said = [line.strip() for line in capfd.readouterr().err.splitlines()]
    assert f"{root}/bin/kt" in said[0] and said[-1] == str(kt)
    assert removal in said if removal else len(said) == 3


@pytest.mark.skipif(sys.platform != "win32", reason="the PATH of Windows")
@pytest.mark.parametrize("profile", [True, False], ids=["conda", "no answer"])
def test_windows_takes_the_saved_path_and_what_the_profile_adds(
    kt, tmp_path, monkeypatch, capfd, profile
):
    """A stand-in PowerShell: the real one would run the profile of who tests."""
    old = tmp_path / "miniconda3"
    (old / "Scripts").mkdir(parents=True)
    (old / "python.exe").touch()
    named = f"#!{old / 'python.exe'}\n".encode()
    (old / "Scripts/kt.exe").write_bytes(b"MZ\x00" + named)
    adds = f"echo path-of-a-new-terminal={old / 'Scripts'};%PATH%" if profile else ""
    # the installer under -ExecutionPolicy Bypass: a new terminal knows nothing of it
    monkeypatch.setenv("PSExecutionPolicyPreference", "Bypass")
    given = "if defined PSExecutionPolicyPreference exit /b"
    shell = tmp_path / "powershell.cmd"
    _file(shell, f"@echo off\n{given}\necho hi\n{adds}\n")
    system = os.path.join(os.environ["SystemRoot"], "System32")
    monkeypatch.setattr(new_terminal, "saved_path", lambda: f"{system};{kt.parent}")
    assert check_first(str(shell)) == (3 if profile else 0)
    said = capfd.readouterr().err
    assert (f"{old / 'python.exe'} -m pip uninstall" in said) is profile
