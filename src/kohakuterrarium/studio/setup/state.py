"""What setup remembers: only facts that nothing else on disk can tell.

``setup.json`` in the config directory never holds a key, a token or an
address. Whether a model works is always asked of the profile code.
"""

import json
import os
import tempfile
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.config_dir import config_dir, config_path
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_VERSION = 1
_WAIT_SECONDS = 5.0


@dataclass(frozen=True)
class SetupState:
    """Where the user is in setup and in the tutorial.

    ``begun`` means that sessions saved from now on are part of the first run,
    ``started`` that a terminal has shown the first question. ``start`` is how the
    user chose to begin: ``ready``, ``own``, or empty before they were asked.
    """

    version: int = _VERSION
    begun: bool = False
    started: bool = False
    dismissed: bool = False
    first_answer: bool = False
    creature: str = ""
    start: str = ""
    lesson: str = ""
    lessons_done: tuple[str, ...] = ()
    practice_dir: str = ""


def load() -> SetupState:
    """The stored state, or a fresh one when there is none."""
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return SetupState()
    except (OSError, ValueError) as e:
        logger.warning("Setup state is unreadable", error=str(e))
        return SetupState()
    return _from_data(data)


def update(change: Callable[[SetupState], SetupState] | None = None, **values: Any):
    """Change the stored state under its lock and return the new one."""
    folder = config_dir()
    lock = FileLock(folder / "setup.json.lock")
    deadline = time.monotonic() + _WAIT_SECONDS
    while True:
        try:
            lock.acquire()
            break
        except FileLockBusy:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.02)
    try:
        state = load()
        state = change(state) if change else replace(state, **values)
        _write(state)
        return state
    finally:
        lock.release()


def _file() -> Path:
    return config_path() / "setup.json"


def _from_data(data: Any) -> SetupState:
    if not isinstance(data, dict):
        return SetupState()
    default = SetupState()
    known = {}
    for field in fields(SetupState):
        value = data.get(field.name)
        if field.name == "lessons_done" and isinstance(value, list):
            known[field.name] = tuple(str(item) for item in value)
        elif type(value) is type(getattr(default, field.name)):
            known[field.name] = value
    return SetupState(**known)


def _write(state: SetupState) -> None:
    path = _file()
    fd, staging = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(asdict(state), stream, indent=2)
        os.replace(staging, path)
    finally:
        Path(staging).unlink(missing_ok=True)


__all__ = ["SetupState", "load", "update"]
