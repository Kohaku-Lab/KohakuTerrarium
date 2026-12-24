"""Windows: delete what is in use once this command has ended."""

import os
import subprocess
from pathlib import Path

from kohakuterrarium import launcher
from kohakuterrarium.launcher.paths import runtime_dir

_REMOVE_ALL = (
    Path(launcher.__file__).with_name("remove_rest.ps1").read_text(encoding="utf-8")
)


def _quoted(paths: list[Path]) -> str:
    return ",".join("'" + str(path).replace("'", "''") + "'" for path in paths)


def remove_later(paths: list[Path], when_empty: list[Path]) -> None:
    """Delete ``paths`` once this process and its parent (the launcher) are gone, then
    those of the folders ``when_empty`` that have nothing in them, in that order.

    What an open KT still uses waits in the runtime folder for the next sign-in."""
    pids = ",".join(str(p) for p in {os.getpid(), os.getppid()})
    beside = runtime_dir()
    script = (
        f"Wait-Process -Id {pids} -ErrorAction SilentlyContinue; Start-Sleep -Seconds 2; "
        f"{_REMOVE_ALL}\n$null = Remove-All @({_quoted(paths)}) {_quoted([beside])}; "
        f"foreach ($p in @({_quoted(when_empty)})) "
        "{ if ((Test-Path -LiteralPath $p) -and -not (Get-ChildItem -LiteralPath $p -Force)) "
        "{ Remove-Item -LiteralPath $p -Force -ErrorAction SilentlyContinue } }"
    )
    # no window (a DETACHED_PROCESS PowerShell never starts); out of the terminal's job when
    # allowed, so closing the terminal does not end it
    base = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
        subprocess, "CREATE_NEW_PROCESS_GROUP", 0
    )
    breakaway = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
    for flags in (base | breakaway, base):
        try:
            subprocess.Popen(  # noqa: S603 - a fixed script over our own paths
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                creationflags=flags,
                close_fds=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return
        except OSError:
            continue


__all__ = ["remove_later"]
