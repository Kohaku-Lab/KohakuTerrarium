"""Run a program that goes outside, and end it when nobody answers there."""

import os
import signal
import subprocess
import tempfile
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.launcher.outside.programs import program_environment
from kohakuterrarium.launcher.outside.told import Way, way_of
from kohakuterrarium.launcher.outside.waiting import CONNECT_S
from kohakuterrarium.utils.outside.clients import client
from kohakuterrarium.utils.process.interpreter import python_command

# A program that is through by then is not looked after.
_PATIENCE_S = 10.0


def run_outside(
    command: list[str],
    url: str,
    elsewhere: Callable[[], bool],
    *,
    slow: Callable[[], bool] | None = None,
    **given: Any,
) -> None:
    """As ``subprocess.run`` with ``check``, but not in vain for minutes; blocks.

    One that takes long is ended when nobody is reached at ``url``, and the ``stderr``
    of the error says why. ``elsewhere`` tells whether the program's own settings lead
    it to another address or through another proxy: then it is left alone. ``slow`` is
    asked beside a program that takes long: it is ended too when there is a better way.
    """
    # Into files: what the program started may hold a pipe open after its end.
    with tempfile.TemporaryFile() as said, tempfile.TemporaryFile() as answer:
        process = subprocess.Popen(command, stdout=answer, stderr=said, **given)
        closed = ""
        try:
            process.wait(_PATIENCE_S)
        except subprocess.TimeoutExpired:
            alone = elsewhere()
            closed = "" if alone else _closed(url)
            asked = slow is not None and not (alone or closed)
            if asked and slow() and process.poll() is None:
                closed = f"\nConnection to {urlsplit(url).hostname} failed: too slow"
            if not closed:
                process.wait()
        finally:
            _end(process, given.get("start_new_session", False))
        said.seek(0)
        stderr = said.read() + closed.encode()
    if process.returncode or closed:
        code = process.returncode or 1
        raise subprocess.CalledProcessError(code, command, stderr=stderr)


def _closed(url: str) -> str:
    """Why nobody is reached at ``url``, or ``""``."""
    way = way_to(url)
    return f"\nConnection to {way.host} failed: {way.said}" if way else ""


def way_to(url: str) -> Way | None:
    """What stands in the way to ``url``, None for nothing; blocks.

    For what a program that failed did not say.
    """
    try:
        with client(timeout=CONNECT_S) as asking, asking.stream("GET", url):
            return None
    except Exception as error:  # Only a way that is closed is a reason.
        return way_of(error)


def _end(process: subprocess.Popen, with_children: bool) -> None:
    if process.poll() is not None:
        return
    if with_children:
        os.killpg(process.pid, signal.SIGTERM)
    else:
        process.terminate()
    try:
        process.wait(5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def run_pip(*args: str) -> subprocess.CompletedProcess[str]:
    """Run pip and return what it said; blocks."""
    return subprocess.run(
        [*python_command(), "-m", "pip", *args],
        env={**program_environment(hurried=True), "PYTHONIOENCODING": "utf-8"},
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def pip_is_set(*names: str) -> bool:
    """Whether the user gave pip one of these settings, such as ``index-url``."""
    return any(pip_setting(name) for name in names)


def pip_setting(name: str) -> str:
    """The value the user gave pip for ``name``, or ``""``; blocks."""
    return pip_settings().get(name, "")


def pip_settings() -> dict[str, str]:
    """What the user gave pip, by the name of each setting; blocks."""
    found: dict[str, str] = {}
    for line in run_pip("config", "list").stdout.splitlines():
        key, _, value = line.partition("=")
        found.setdefault(key.rpartition(".")[2], value.strip("'\""))
    # A Python without pip does not tell them, and uv is run in its place.
    for name in ("index-url", "extra-index-url", "trusted-host", "no-index"):
        if given := os.environ.get(f"PIP_{name.replace('-', '_').upper()}"):
            found.setdefault(name, given)
    return found


__all__ = [
    "pip_is_set",
    "pip_setting",
    "pip_settings",
    "run_outside",
    "run_pip",
    "way_to",
]
