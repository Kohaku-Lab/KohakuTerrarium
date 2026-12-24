"""Run a script of the creature; the programs it opens stay open."""

import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.computer.windows.hand.console import at_console_of
from kohakuterrarium.computer.windows.hand.leaving import (
    with_their_launchers,
    with_what_they_started,
)

OUTPUT_BYTES = 20_000
ASK_EVERY_S = 0.1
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
    """Run ``code`` in ``folder``: PowerShell, or Python when it says so."""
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
        while child.poll() is None and time.monotonic() < until and not stop.is_set():
            time.sleep(ASK_EVERY_S)
        ended = child.poll()
        if ended is None:
            _end(api, child)
        size = out.seek(0, os.SEEK_END)
        out.seek(max(0, size - OUTPUT_BYTES))
        text = out.read().decode("utf-8", "replace").strip()
    return {"exit": ended, "text": text, "cut": size > OUTPUT_BYTES}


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
