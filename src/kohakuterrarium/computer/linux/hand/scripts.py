"""Run a script of the creature beside the screen."""

import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any

OUTPUT_BYTES = 20_000
ASK_EVERY_S = 0.2
COMMANDS = {"bash": ["bash", "-c"], "python": [sys.executable, "-c"]}


def run_script(
    language: str, code: str, timeout: float, stop: threading.Event
) -> dict[str, Any]:
    """Run ``code`` in the home folder; programs it leaves in the background stay."""
    # a file, as a program left running would keep a pipe open
    with tempfile.TemporaryFile() as out:
        child = subprocess.Popen(
            [*COMMANDS[language], code],
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            cwd=os.path.expanduser("~"),
            start_new_session=True,
        )
        until = time.monotonic() + timeout
        code_out = child.poll()
        while code_out is None and time.monotonic() < until and not stop.is_set():
            try:
                code_out = child.wait(timeout=ASK_EVERY_S)
            except subprocess.TimeoutExpired:
                continue
        if code_out is None:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait()
        size = out.seek(0, os.SEEK_END)
        out.seek(max(0, size - OUTPUT_BYTES))
        text = out.read().decode("utf-8", "replace").strip()
    return {"exit": code_out, "text": text, "cut": size > OUTPUT_BYTES}
