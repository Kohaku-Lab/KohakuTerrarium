"""Which processes of this KT still run once the server has ended."""

import os
import re
import subprocess
import sys
from pathlib import Path

from kohakuterrarium.cli.uninstall.own import own_folders
from kohakuterrarium.hosting.installs.shims import SHIM_SUBCOMMANDS

# Python with KT as its module, with the line the launcher hands on, or with a ``kt`` command.
_KT = re.compile(
    rf"-m kohakuterrarium|from kohakuterrarium\."
    rf"|[/\\](?:{'|'.join(SHIM_SUBCOMMANDS)})(?:\.exe)?(?=[\"\s]|$)"
)
# What a framework Python of macOS is called once it runs, whatever path started it; the
# one of a virtual environment too, so that only its script tells whose it is.
_APP_OF_PYTHON = "Python.app/Contents/MacOS/Python"
_WINDOWS = (
    "[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-CimInstance Win32_Process | "
    'ForEach-Object { "$($_.ProcessId) $($_.ParentProcessId) $($_.CommandLine)" }'
)


def _from_proc() -> list[str]:
    lines = []
    for folder in Path("/proc").glob("[0-9]*"):
        try:
            words = (folder / "cmdline").read_bytes().decode(errors="replace")
            status = (folder / "status").read_text(errors="replace")
        except OSError:  # it ended meanwhile
            continue
        parent = re.search(r"^PPid:\s*(\d+)", status, re.MULTILINE)
        if parent:
            lines.append(f"{folder.name} {parent[1]} {words.replace(chr(0), ' ')}")
    return lines


def _lines() -> list[str]:
    """Each process of this computer: its id, that of its parent, its command line."""
    if sys.platform == "linux":
        return _from_proc()
    command = ["/bin/ps", "-axww", "-o", "pid=,ppid=,args="]
    if sys.platform == "win32":
        system = os.environ.get("SYSTEMROOT", r"C:\Windows")
        program = rf"{system}\System32\WindowsPowerShell\v1.0\powershell.exe"
        command = [program, "-NoProfile", "-NonInteractive", "-Command", _WINDOWS]
    try:
        done = subprocess.run(
            command,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    return done.stdout.decode("utf-8", errors="replace").splitlines()


def _own_places() -> tuple[str, ...]:
    """What the paths begin with that the programs of this KT start from."""
    folders = own_folders()
    if sys.prefix == sys.base_prefix:
        folders.append(Path(sys.base_prefix, "Resources", _APP_OF_PYTHON).parent)
    places = {str(one) for each in folders for one in (each, each.resolve())}
    return tuple(os.path.join(os.path.normcase(one), "") for one in places)


def _starts_from(command: str, places: tuple[str, ...]) -> bool:
    program = command.lstrip('"')
    script = program.partition(f"{_APP_OF_PYTHON} ")[2]
    return any(os.path.normcase(one).startswith(places) for one in (program, script))


def still_open() -> list[int]:
    """Those that a person started, without this command and without their children."""
    own = _own_places()
    parents, found = {}, set()
    for line in _lines():
        pid, parent, command = [*line.split(maxsplit=2), "", "", ""][:3]
        if not (pid.isdigit() and parent.isdigit()):
            continue
        parents[int(pid)] = int(parent)
        if _starts_from(command, own) and _KT.search(command):
            found.add(int(pid))
    above = os.getpid()
    while above in parents:
        found.discard(above)
        above = parents.pop(above)
    return sorted(pid for pid in found if parents.get(pid) not in found)


__all__ = ["still_open"]
