"""Which processes of this KT still run once the server has ended."""

import os
from pathlib import Path

import psutil

from kohakuterrarium.cli.shims import SHIM_SUBCOMMANDS
from kohakuterrarium.cli.uninstall.own import is_inside, own_folders


def _runs_kt(command: list[str]) -> bool:
    """Whether Python was started with ``-m kohakuterrarium…`` or a ``kt`` command."""
    script, module = [*command[1:3], "", ""][:2]
    return Path(script).stem in SHIM_SUBCOMMANDS or (
        script == "-m" and module.partition(".")[0] == "kohakuterrarium"
    )


def still_open() -> list[int]:
    """Those that a person started, without this command and without their children."""
    own, found = own_folders(), {}
    me = psutil.Process()
    skipped = {me.pid, *(one.pid for one in me.parents())}
    for process in psutil.process_iter(["cmdline", "ppid"]):
        command = process.info["cmdline"] or []
        if process.pid in skipped or not command or not os.path.isabs(command[0]):
            continue
        if _runs_kt(command) and is_inside(Path(command[0]), own):
            found[process.pid] = process.info["ppid"]
    return sorted(pid for pid, parent in found.items() if parent not in found)


__all__ = ["still_open"]
