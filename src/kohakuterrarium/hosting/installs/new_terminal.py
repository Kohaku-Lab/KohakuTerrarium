"""The PATH of a terminal that is opened now, which can be another one than here.

The start files of a shell put folders on it (conda puts itself first), and an environment
that is active here is not there.
"""

import os
import signal
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path

from kohakuterrarium.utils.platform.system_program import system_program
from kohakuterrarium.utils.platform.user_path import saved_path

WAIT_SECONDS = 10.0
_MARK = "path-of-a-new-terminal="
# What KT, an active environment or ``powershell -ExecutionPolicy`` put here.
_OF_HERE = ("KT_", "PYTHON", "VIRTUAL_ENV", "CONDA_", "_CE_", "PSEXECUTIONPOLICY")
# Set where the terminals of a Linux are login shells, as those of macOS always are.
_LOGIN = ("SSH_CONNECTION", "WSL_DISTRO_NAME")


def new_terminal_path(shell: str = "") -> str:
    """The PATH after the start files of ``shell`` (default: that of the user); where it
    does not tell in time, the one that is known without it."""
    if sys.platform == "win32":
        known = saved_path()
        named = Path(shell).stem.lower() in ("powershell", "pwsh")
        tell = f"[Console]::WriteLine('{_MARK}' + $env:Path)"
        utf8 = "[Console]::OutputEncoding = [Text.Encoding]::UTF8"
        program = shell if named else system_program("powershell")
        words = [program, "-NoLogo", "-NonInteractive"]
        return _told([*words, "-Command", f"{utf8}; {tell}"], known) or known
    known = os.environ.get("PATH", "")
    if not (shell := shell or os.environ.get("SHELL", "")):
        return known
    is_login = sys.platform == "darwin" or any(name in os.environ for name in _LOGIN)
    tell = f"printf '\\n%s%s\\n' '{_MARK}' \"$PATH\""
    words = [shell, *(["-l"] if is_login else []), "-i", "-c", tell]
    return _told(words, _without_active(known)) or known


def _without_active(path: str) -> str:
    active = [os.environ.get(name) for name in ("VIRTUAL_ENV", "CONDA_PREFIX")]
    folders = {os.path.join(one, "bin") for one in active if one}
    return os.pathsep.join(
        one for one in path.split(os.pathsep) if one.rstrip("/") not in folders
    )


def _told(words: list[str], path: str) -> str:
    """What the shell started by ``words`` says of its PATH; empty when it does not."""
    env = {
        name: value
        for name, value in os.environ.items()
        if not name.upper().startswith(_OF_HERE) and name.upper() != "PATH"
    }
    with tempfile.TemporaryFile() as said:
        with suppress(OSError):
            _run(words, {**env, "PATH": path}, said)
        said.seek(0)
        text = said.read().decode("utf-8", errors="surrogateescape")
    return text.rpartition(_MARK)[2].splitlines()[0] if _MARK in text else ""


def _run(words: list[str], env: Mapping[str, str], out) -> None:
    """Run it without a terminal, and end it when it takes too long. Its output goes to
    a file, which a program it leaves running does not hold open for us."""
    shell = subprocess.Popen(
        words,
        stdin=subprocess.DEVNULL,
        stdout=out,
        stderr=subprocess.DEVNULL,
        env=env,
        cwd=Path.home(),
        start_new_session=sys.platform != "win32",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        shell.wait(WAIT_SECONDS)
    except subprocess.TimeoutExpired:
        if sys.platform == "win32":
            shell.kill()
        else:
            with suppress(ProcessLookupError):
                os.killpg(shell.pid, signal.SIGKILL)
        shell.wait()


__all__ = ["new_terminal_path"]
