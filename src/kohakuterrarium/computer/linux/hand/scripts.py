"""Run a script of the creature beside the screen."""

import os
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from typing import Any

from kohakuterrarium.computer.linux.hand.ending import end_script, waits_for_window

OUTPUT_BYTES = 20_000
ASK_EVERY_S = 0.2
LOOK_EVERY_S = 1.0
# A script that waited so long for nothing but a program with a window goes on beside.
WAITS_S = 8.0
COMMANDS = {"bash": ["bash", "-c"], "python": [sys.executable, "-c"]}


def run_script(
    language: str,
    code: str,
    timeout: float,
    stop: threading.Event,
    with_window: Callable[[], set[int]],
) -> dict[str, Any]:
    """Run ``code`` in the home folder; the programs it opens stay open.

    ``with_window`` tells the processes that have a window. ``waits`` in the answer: it
    goes on by itself once a program it opened is closed.
    """
    command = [*COMMANDS[language], code]
    # a file, as a program left running would keep a pipe open
    with tempfile.TemporaryFile() as out:
        child = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            cwd=os.path.expanduser("~"),
            start_new_session=True,
        )
        until = time.monotonic() + timeout
        code_out, waits = child.poll(), False
        looked = busy = time.monotonic()
        while code_out is None and time.monotonic() < until and not stop.is_set():
            try:
                code_out = child.wait(timeout=ASK_EVERY_S)
            except subprocess.TimeoutExpired:
                pass
            now = time.monotonic()
            if code_out is not None or now - looked < LOOK_EVERY_S:
                continue
            looked = now
            if not waits_for_window(child.pid, with_window()):
                busy = now
            elif waits := now - busy >= WAITS_S:
                break
        if code_out is None and not waits:
            if end_script(child.pid, command, with_window()):
                child.wait()
        size = out.seek(0, os.SEEK_END)
        out.seek(max(0, size - OUTPUT_BYTES))
        text = out.read().decode("utf-8", "replace").strip()
    waits = waits and code_out is None
    return {"exit": code_out, "text": text, "cut": size > OUTPUT_BYTES, "waits": waits}
