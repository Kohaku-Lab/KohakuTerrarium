"""What is at the server: the computer, the KTs, and the worker of this host."""

import asyncio
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
from contextlib import suppress
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from kohakuterrarium.laboratory.pairing.joined import JoinedFile
from kohakuterrarium.laboratory.pairing.meeting import ALIVE_SECONDS, NOTE, read_note
from kohakuterrarium.machines.by_ssh.there.place import (
    FROM,
    WHOLE,
    base_of,
    brought_python,
    home_of,
    installs,
)
from kohakuterrarium.utils.process.identity import Match, match

# A worker of another computer that shares this home is taken for alive for so long.
SILENT_S = 4 * ALIVE_SECONDS
_SHELL_S = 20.0
# A KT on a slow share takes long to start.
_KT_S = 60.0
_MARK = "kt-environment"
# What belongs to this login and not to the user's own environment.
_OF_THE_LOGIN = ("SSH_", "KT_", "TMUX", "STY", "SHLVL", "PWD", "OLDPWD", "_")


def look(folder: str, worker: str) -> dict[str, Any]:
    """The facts on which KT decides what to do (blocking)."""
    home = home_of(folder, worker)
    now = JoinedFile(home).read()
    return {
        "host": platform.node(),
        "port": _port_of_ssh(),
        "system": platform.system(),
        "machine": platform.machine(),
        "libc": _libc(),
        "release": platform.mac_ver()[0] or platform.libc_ver()[1],
        "base": str(base_of(folder)),
        "free": _free(base_of(folder)),
        "brought": _brought(),
        "installs": whole_installs(folder),
        "pairing": now.id if now else "",
        "worker": worker_at(home),
        "from": _text(home / FROM),
    }


def _text(path: Path) -> str:
    with suppress(OSError):
        return path.read_text(encoding="utf-8").strip()
    return ""


def _port_of_ssh() -> str:
    """The port of this computer at which the line came in."""
    port = os.environ.get("SSH_CONNECTION", "").rpartition(" ")[2]
    return port if port.isdigit() else ""


def _libc() -> str:
    musl = sys.platform == "linux" and any(Path("/lib").glob("ld-musl-*"))
    return "musl" if musl else "gnu"


def _brought() -> str:
    """The version of the Python that KT brought, when this one is it."""
    is_it = Path(sys.base_prefix).resolve() == brought_python().resolve()
    return platform.python_version() if is_it else ""


def _free(folder: Path) -> int:
    there = next(one for one in (folder, *folder.parents) if one.is_dir())
    return shutil.disk_usage(there).free


def whole_installs(folder: str) -> list[dict[str, Any]]:
    """The installs of KT's own here, the newest first (blocking)."""
    found = []
    for mark in installs(folder).glob(f"*/{WHOLE}"):
        try:
            facts = json.loads(mark.read_text(encoding="utf-8"))
            at = int(mark.stat().st_mtime)
        except (OSError, ValueError):
            continue
        found.append({**facts, "name": mark.parent.name, "at": at})
    return sorted(found, key=lambda one: -one["at"])


def worker_at(home: Path) -> dict[str, Any]:
    """Whether the worker in ``home`` is alive: ``here`` with its ``socket`` and the
    version of its ``laboratory``, or at the computer ``host`` that has the same home
    (blocking)."""
    note = read_note(home)
    if not note:
        return {"state": "off"}
    host = str(note.get("host") or "")
    if host != platform.node():
        return {"state": "elsewhere" if _is_fresh(home) else "off", "host": host}
    pid, written = int(note.get("pid") or 0), float(note.get("since") or 0)
    recorded = datetime.fromtimestamp(written, timezone.utc)
    if match(pid, note.get("process"), recorded) is not Match.SAME:
        return {"state": "off", "host": host}
    return {
        "state": "here",
        "host": host,
        "socket": str(note.get("socket") or ""),
        "laboratory": str(note.get("laboratory") or ""),
    }


def _is_fresh(home: Path) -> bool:
    """Whether the note was renewed lately, by the clock of the disk it lies on."""
    probe = home / f".look-{os.getpid()}"
    try:
        probe.write_text("", encoding="utf-8")
        now = probe.stat().st_mtime
        probe.unlink()
        return now - (home / NOTE).stat().st_mtime < SILENT_S
    except OSError:
        return False


async def environment() -> dict[str, str]:
    """The environment that a login of the user gives, for the worker and its programs.

    What the shell of a single command has is often without the user's own folders.
    """
    shell = os.environ.get("SHELL") or "/bin/sh"
    printed = f"import os,json;print('{_MARK}'+json.dumps(dict(os.environ))+'{_MARK}')"
    script = f"exec '{sys.executable}' -I -c \"{printed}\""
    told = await _said([shell, "-l", "-c", script], dict(os.environ), _SHELL_S)
    try:
        found = json.loads(told.split(_MARK)[1])
    except (ValueError, IndexError):
        found = dict(os.environ)
    return {k: v for k, v in found.items() if not k.startswith(_OF_THE_LOGIN)}


async def users_kts() -> list[dict[str, Any]]:
    """The KTs of the user here that know how to wait for a host: the ``command`` of each,
    its ``version`` and that of its ``laboratory``."""
    env = await environment()
    paths = [env.get("PATH", ""), str(Path.home() / ".local/bin")]
    named = [shutil.which("kt", path=path) for path in paths]
    found = []
    for program in dict.fromkeys(one for one in named if one):
        said = await _said([program, "lab-client", "--about"], env, _KT_S)
        try:
            about = json.loads(said.strip().splitlines()[-1])
            found.append({**about, "command": program})
        except (ValueError, IndexError, TypeError):
            continue
    return found


async def _said(command: list[str], env: dict[str, str], seconds: float) -> str:
    """What a program prints; nothing for one that does not end in time."""
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
            start_new_session=True,
        )
    except OSError:
        return ""
    try:
        told, _ = await asyncio.wait_for(process.communicate(), seconds)
        return told.decode("utf-8", "replace")
    except asyncio.TimeoutError:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        return ""


async def pairings(folder: str, worker: str) -> list[dict[str, str]]:
    """The pairings that the worker of this host has and had here, whose keys show the
    host that it is the same."""
    joined = JoinedFile(home_of(folder, worker))
    now = await asyncio.to_thread(joined.read)
    before = await asyncio.to_thread(joined.left)
    return [asdict(one) for one in ([now] if now else []) + before]


__all__ = [
    "environment",
    "look",
    "pairings",
    "users_kts",
    "whole_installs",
    "worker_at",
]
