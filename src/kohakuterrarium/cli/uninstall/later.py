"""Windows: delete what is in use once this command has ended."""

import os
import subprocess
import uuid
from pathlib import Path

from kohakuterrarium import launcher
from kohakuterrarium.hosting.installs.shims import build_plan
from kohakuterrarium.launcher.paths import runtime_dir
from kohakuterrarium.utils.platform.system_program import system_program

_REMOVAL = Path(launcher.__file__).with_name("removal.ps1").read_text(encoding="utf-8")

# Gives each path another name at once, so that a KT installed right after finds its place
# free, and says what each is called then. One that a program uses keeps its name.
_ASIDE = """function Move-Aside([string[]] $Paths, [string] $Ending) {
    $until = (Get-Date).AddSeconds(3)
    foreach ($one in $Paths) {
        while (Test-Path -LiteralPath $one) {
            try { [IO.Directory]::Move($one, "$one$Ending"); "$one$Ending"; break }
            catch { if ((Get-Date) -gt $until) { $one; break }; Start-Sleep -Milliseconds 200 }
        }
    }
}"""


def _mark() -> Path | None:
    """A file that is there until the places are free; ``install.ps1`` waits for its end."""
    mark = build_plan().target_dir.with_name("removing")
    try:
        mark.parent.mkdir(parents=True, exist_ok=True)
        mark.touch()
    except OSError:
        return None
    return mark


def _quoted(paths: list[Path]) -> str:
    return ",".join("'" + str(path).replace("'", "''") + "'" for path in paths)


def remove_later(paths: list[Path], when_empty: list[Path]) -> None:
    """Delete ``paths`` once this process and its parent (the launcher) are gone, then
    those of the folders ``when_empty`` that have nothing in them, in that order. Their
    places are free within seconds; thousands of files take longer to go.

    What an open KT still uses waits in the runtime folder for the next sign-in."""
    pids = ",".join(str(p) for p in {os.getpid(), os.getppid()})
    beside, mark = runtime_dir(), _mark()
    script = (
        f"{_REMOVAL}\n{_ASIDE}\n"
        f"Wait-Process -Id {pids} -ErrorAction SilentlyContinue; "
        f"$going = @(Move-Aside @({_quoted(paths)}) '.removed-{uuid.uuid4().hex[:8]}'); "
        f"Remove-Item -LiteralPath {_quoted([mark or beside / 'none'])} -ErrorAction "
        f"SilentlyContinue; $null = Remove-All $going {_quoted([beside])}; "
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
    shell = (system_program("powershell"), "-NoProfile", "-NonInteractive", "-Command")
    for flags in (base | breakaway, base):
        try:
            subprocess.Popen(  # noqa: S603 - a fixed script over our own paths
                [*shell, script],
                creationflags=flags,
                close_fds=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return
        except OSError:
            continue
    if mark:
        mark.unlink(missing_ok=True)


__all__ = ["remove_later"]
