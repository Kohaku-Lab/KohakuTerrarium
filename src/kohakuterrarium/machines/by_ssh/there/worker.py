"""The worker of one host at the server: its start, its end, and taking it away."""

import asyncio
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path
from typing import Any

from kohakuterrarium.laboratory.pairing.joined import Joined, JoinedFile
from kohakuterrarium.laboratory.pairing.meeting import END, NOTE
from kohakuterrarium.machines.by_ssh.there.look import environment, worker_at
from kohakuterrarium.machines.by_ssh.there.place import (
    FROM,
    WHOLE,
    base_of,
    brought_python,
    home_of,
    install_of,
    installs,
    python_of,
)
from kohakuterrarium.utils.process.claim import SILENT_SECONDS, Watch, read_claim
from kohakuterrarium.utils.file.private import write_private_text

LOG = "worker.log"
_LOG_LIMIT = 5_000_000
# The first start on a slow share reads thousands of files.
_START_S, _END_S, _LOOK_S = 180.0, 45.0, 0.2
_TAIL = 2000
# A worker there hears of it at its next count, and has time to end.
_END_ELSEWHERE_S = SILENT_SECONDS + 10.0
# An install takes no longer.
_COMING_S = 3600.0


class NotStartedError(RuntimeError):
    """The worker ended at once; the text has its last words."""


def keep(folder: str, worker: str, pairing: dict[str, str], name: str) -> None:
    """Write the pairing into the folder of the worker, for its user alone (blocking)."""
    home = home_of(folder, worker)
    for one in (base_of(folder), home.parent, home):
        one.mkdir(mode=0o700, parents=True, exist_ok=True)
    home.chmod(0o700)
    JoinedFile(home).write(Joined(**pairing))
    settings = home / "client.yaml"
    if not settings.exists():
        # JSON is YAML too.
        write_private_text(settings, json.dumps({"client_name": name}) + "\n")


async def start(folder: str, worker: str, install: str, command: str) -> dict[str, Any]:
    """Start the worker from KT's own ``install`` or the user's ``command``, and wait until
    it can be met. One that runs already is left as it is."""
    home = home_of(folder, worker)
    now = await asyncio.to_thread(worker_at, home)
    if now["state"] != "off":
        return now
    words = ["lab-client", "--home-dir", str(home)]
    if install:
        # ``-I``: no library of the user's own Python gets in.
        python = python_of(install_of(folder, install))
        words = [python, "-I", "-m", "kohakuterrarium", *words]
    else:
        words = [command, *words]
    log = home / LOG
    if log.exists() and log.stat().st_size > _LOG_LIMIT:
        log.replace(home / f"{LOG}.old")
    (home / FROM).write_text(install or command, encoding="utf-8")
    env = {**await environment(), "KT_CONFIG_DIR": str(home)}
    with log.open("ab") as out:
        began = out.tell()
        process = subprocess.Popen(
            words,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=out,
            env=env,
            cwd=Path.home(),
            start_new_session=True,
        )
    until = asyncio.get_running_loop().time() + _START_S
    while (now := await asyncio.to_thread(worker_at, home))["state"] != "here":
        ended = process.poll() is not None
        if ended or asyncio.get_running_loop().time() > until:
            if not ended:
                process.kill()
            raise NotStartedError(_tail(log, began))
        await asyncio.sleep(_LOOK_S)
    return now


def _tail(log: Path, began: int) -> str:
    with log.open("rb") as said:
        said.seek(max(began, said.seek(0, os.SEEK_END) - _TAIL))
        lines = said.read().decode("utf-8", "replace").strip().splitlines()
    return lines[-1] if lines else ""


async def end(folder: str, worker: str) -> bool:
    """End the worker, also one at another computer with this home; whether it ended.

    One at another computer has ended too when it does not count on: that computer is off
    or cut from the home, and the worker ends by itself when it finds its note gone.
    """
    home = home_of(folder, worker)
    now = await asyncio.to_thread(worker_at, home)
    if now["state"] == "elsewhere":
        return await _end_elsewhere(home)
    if now["state"] == "here":
        await _end_here(home)
    # One that was killed left it.
    (home / NOTE).unlink(missing_ok=True)
    return True


async def _end_here(home: Path) -> None:
    pid = int(read_claim(home / NOTE).get("pid") or 0)
    with suppress(ProcessLookupError):
        os.kill(pid, signal.SIGTERM)
    until = asyncio.get_running_loop().time() + _END_S
    while (await asyncio.to_thread(worker_at, home))["state"] == "here":
        if asyncio.get_running_loop().time() > until:
            with suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
            return
        await asyncio.sleep(_LOOK_S)


async def _end_elsewhere(home: Path) -> bool:
    (home / END).write_text("", encoding="utf-8")
    watch = Watch()
    until = asyncio.get_running_loop().time() + _END_ELSEWHERE_S
    while not watch.is_gone(note := await asyncio.to_thread(read_claim, home / NOTE)):
        if asyncio.get_running_loop().time() > until:
            return False
        await asyncio.sleep(_LOOK_S)
    if note:
        (home / NOTE).unlink(missing_ok=True)
    return True


async def remove(folder: str, worker: str) -> dict[str, Any]:
    """End the worker and delete its folder, every install that no other worker here was
    started from, and the Python that KT brought to look around. ``left``: whether
    something of it is still there; what other hosts have here does not count."""
    ended, home = await end(folder, worker), home_of(folder, worker)
    if ended:
        await asyncio.to_thread(shutil.rmtree, home, True)
        await asyncio.to_thread(drop_unused, folder, "")
        await asyncio.to_thread(_drop_empty, folder)
        await _drop_python()
    left = home.exists() or (
        base_of(folder).exists() and not any(home.parent.glob("*"))
    )
    return {"ended": ended, "left": left}


def drop_unused(folder: str, wanted: str) -> None:
    """Delete the installs that are neither ``wanted`` nor used by a worker, unless
    another host puts one there now (blocking)."""
    used = {wanted}
    for note in (base_of(folder) / "workers").glob(f"*/{FROM}"):
        with suppress(OSError):
            used.add(note.read_text(encoding="utf-8").strip())
    if not installs(folder).is_dir():
        return
    now = time.time()
    for one in installs(folder).iterdir():
        is_coming = not (one / WHOLE).exists() and now - one.stat().st_mtime < _COMING_S
        if one.name not in used and not is_coming:
            shutil.rmtree(one, ignore_errors=True)


async def _drop_python() -> None:
    """Delete the Python that this runs in when KT brought it and nothing else uses it."""
    own = brought_python()
    if not sys.executable.startswith(f"{own}{os.sep}"):
        return
    asks = ["ps", "-A", "-o", "pid=", "-o", "args="]
    try:
        listed = await asyncio.create_subprocess_exec(*asks, stdout=subprocess.PIPE)
    except OSError:
        return
    told, _ = await listed.communicate()
    rows = [row.split(None, 1) for row in told.decode("utf-8", "replace").splitlines()]
    others = [r for r in rows if len(r) == 2 and r[1].startswith(f"{own}{os.sep}")]
    if [int(pid) for pid, _ in others] == [os.getpid()]:
        await asyncio.to_thread(shutil.rmtree, own, True)
        for one in (own.parent / "tmp", own.parent):
            with suppress(OSError):
                one.rmdir()


def _drop_empty(folder: str) -> None:
    """Take away what is empty; what somebody else put there stays (blocking)."""
    base = base_of(folder)
    for one in (installs(folder), base / "workers", base):
        with suppress(OSError):
            one.rmdir()


__all__ = ["NotStartedError", "drop_unused", "end", "keep", "remove", "start"]
