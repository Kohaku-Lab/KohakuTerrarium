"""Run a script of the creature; the programs it opens stay open."""

import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.computer.macos.hand.owners import Owners

# Names the words, as JSON, that a script starts behind.
HELD_BY = "KT_HELD_BY"
OUTPUT_BYTES = 20_000
ASK_EVERY_S, LOOK_EVERY_S = 0.1, 0.4
# A shell that waits takes the processor for less than this in ``WAITS_S``.
IDLE_S = 0.1
# A script that did nothing for so long, with a window open, waits for that program.
WAITS_S = 8.0
ENDS_S = 1.0


def command_of(language: str, code: str) -> list[str]:
    """What runs ``code``, held as the sandbox of the creature wants it."""
    held = json.loads(os.environ.get(HELD_BY) or "[]")
    if language == "python":
        return [*held, sys.executable, "-X", "utf8", "-c", code]
    return [*held, "/bin/bash", "-c", code]


def run_script(
    api,
    owners: Owners,
    language: str,
    code: str,
    timeout: float,
    folder: Path,
    stop: threading.Event,
) -> dict[str, Any]:
    """Run ``code`` in ``folder``.

    ``waits`` in the answer: it goes on by itself once a program it opened is closed.
    """
    # a file, as a program left open would keep a pipe open
    with tempfile.TemporaryFile() as out:
        child = subprocess.Popen(
            command_of(language, code),
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            cwd=folder,
            start_new_session=True,
        )
        owners.sessions.add(child.pid)
        until = time.monotonic() + timeout
        worked: dict[int, float] = {}
        still_since, waits, looked = time.monotonic(), False, 0.0
        while child.poll() is None and time.monotonic() < until and not stop.is_set():
            time.sleep(ASK_EVERY_S)
            if time.monotonic() - looked < LOOK_EVERY_S:
                continue
            looked = time.monotonic()
            apart = _with_window(api, child.pid)
            now = {p: api.worked_s(p) for p in _started(api, child.pid) - apart}
            if now.keys() != worked.keys() or sum(now.values()) >= IDLE_S + sum(
                worked.values()
            ):
                worked, still_since = now, looked
            elif looked - still_since >= WAITS_S and apart:
                waits = True
                break
        ended = child.poll()
        if ended is None and not waits:
            _end(api, child)
        size = out.seek(0, os.SEEK_END)
        out.seek(max(0, size - OUTPUT_BYTES))
        text = out.read().decode("utf-8", "replace").strip()
    waits = waits and ended is None
    return {"exit": ended, "text": text, "cut": size > OUTPUT_BYTES, "waits": waits}


def _started(api, script: int) -> set[int]:
    """The script and all that it started, also what it no longer waits for."""
    return {process for process in api.running() if api.session(process) == script}


def _with_window(api, script: int) -> set[int]:
    """Programs of the script that have a window, with what they started."""
    shown = {window.process for window in api.windows()}
    return {
        process
        for process in _started(api, script)
        if process != script and shown & set(api.lineage(process))
    }


def _end(api, child: subprocess.Popen) -> None:
    """End a script and what works for it; the programs with a window stay."""
    working = _started(api, child.pid) - _with_window(api, child.pid)
    for process in working - {child.pid}:
        api.end(process)
    child.terminate()
    try:
        child.wait(ENDS_S)
    except subprocess.TimeoutExpired:
        child.send_signal(signal.SIGKILL)
        child.wait()
