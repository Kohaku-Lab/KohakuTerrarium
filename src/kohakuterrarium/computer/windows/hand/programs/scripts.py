"""Run a script of the creature; the programs it opens stay open."""

import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.computer.windows.hand.programs.console import at_console_of
from kohakuterrarium.computer.windows.hand.programs.leaving import (
    with_their_launchers,
    with_what_they_started,
)

OUTPUT_BYTES = 20_000
ASK_EVERY_S = 0.1
LOOK_EVERY_S = 0.4
# An idle PowerShell takes the processor for less than this in ``WAITS_S``.
IDLE_S = 0.1
# A script that did nothing for so long, with a window open, waits for that program.
WAITS_S = 8.0
_UTF8 = "[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); "
_POWERSHELL = ("powershell.exe", "-NoProfile", "-NonInteractive", "-Command")


def command_of(language: str, code: str) -> list[str]:
    if language == "python":
        return [sys.executable, "-X", "utf8", "-c", code]
    return [*_POWERSHELL, _UTF8 + code]


def run_script(
    api,
    language: str,
    code: str,
    timeout: float,
    folder: Path,
    stop: threading.Event,
) -> dict[str, Any]:
    """Run ``code`` in ``folder``: PowerShell, or Python when it says so.

    ``waits`` in the answer: it goes on by itself once a program it opened is closed.
    """
    known = set(api.windows())
    # a file, as a program left open would keep a pipe open
    with tempfile.TemporaryFile() as out:
        child = subprocess.Popen(
            command_of(language, code),
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            cwd=folder,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        until = time.monotonic() + timeout
        worked: dict[int, float] = {}
        still_since, waits, looked = time.monotonic(), False, 0.0
        while child.poll() is None and time.monotonic() < until and not stop.is_set():
            time.sleep(ASK_EVERY_S)
            if time.monotonic() - looked < LOOK_EVERY_S:
                continue
            looked = time.monotonic()
            now = _worked(api, child.pid)
            if now.keys() != worked.keys() or sum(now.values()) >= IDLE_S + sum(
                worked.values()
            ):
                worked, still_since = now, looked
            elif looked - still_since >= WAITS_S and _opened(api, known):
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


def _worked(api, script: int) -> dict[int, float]:
    """How long the processor worked for a script and for what it started, except
    programs with a window."""
    shown = {api.process_of(window) for window in api.windows()}
    apart = with_what_they_started(api, shown)
    started = with_what_they_started(api, {script}) - (apart - {script})
    return {process: api.worked(process) for process in started}


def _opened(api, known: set[int]) -> bool:
    """Whether a program opened a window since then."""
    return any(
        api.title(window) and not api.is_furniture(window)
        for window in set(api.windows()) - known
    )


def _end(api, child: subprocess.Popen) -> None:
    """End a script and what runs in its console, except programs with a window.

    What it opened apart from itself, as with ``Start-Process``, has another console
    or none.
    """
    inside = at_console_of(child.pid)
    open_now = inside & {api.process_of(window) for window in api.windows()}
    child.kill()
    child.wait()
    open_now = with_their_launchers(api, open_now - {child.pid})
    stay = with_what_they_started(api, open_now)
    for process in inside - stay - {child.pid}:
        api.end(process)
