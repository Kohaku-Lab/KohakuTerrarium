"""Run a program that must not outlive the process that wanted it."""

import os
import signal
import subprocess
import threading
from contextlib import suppress
from typing import BinaryIO

from kohakuterrarium.utils.process_job import join_own_job


def run_owned(
    command: list[str],
    parent_input: BinaryIO,
    *,
    env: dict[str, str] | None = None,
    alone: bool = False,
) -> int:
    """Run ``command`` until it ends or ``parent_input`` closes; returns its exit code.

    The pipe closes when the process that holds its other end exits, crashes included.
    What the program started, such as the real one behind a wrapper, ends with it unless
    it is ``alone``; on POSIX this process has to be the first of its group for that.
    """
    if os.name == "nt" and not alone:
        join_own_job()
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
        if os.name == "posix" and not alone:
            _end_group()


def _end_group() -> None:
    """End what is left of the group this process is the first of."""
    if os.getpgrp() != os.getpid():
        return
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    with suppress(ProcessLookupError, PermissionError):
        os.killpg(os.getpid(), signal.SIGTERM)


__all__ = ["run_owned"]
