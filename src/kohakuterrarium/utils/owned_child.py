"""Run a program that must not outlive the process that wanted it."""

import subprocess
import threading
from typing import BinaryIO


def run_owned(
    command: list[str], parent_input: BinaryIO, *, env: dict[str, str] | None = None
) -> int:
    """Run ``command`` until it ends or ``parent_input`` closes; returns its exit code.

    The pipe closes when the process that holds its other end exits, crashes included.
    """
    stopped = threading.Event()
    # A thread inside a buffered read makes the interpreter abort when it exits.
    pipe = getattr(parent_input, "raw", parent_input)

    def watch_parent():
        try:
            pipe.read()
        finally:
            stopped.set()

    threading.Thread(target=watch_parent, daemon=True).start()
    child = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        close_fds=True,
    )
    try:
        while child.poll() is None and not stopped.wait(0.2):
            pass
        return child.returncode if child.returncode is not None else 0
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


__all__ = ["run_owned"]
