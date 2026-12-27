"""What setup remembers: only facts that nothing else on disk can tell.

``setup.json`` in the config directory never holds a key, a token or an
address. Whether a model works is always asked of the profile code.
"""

import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.config_dir import config_dir, config_path
from kohakuterrarium.utils.file.atomic import (
    read_all,
    read_json_to_change,
    write_json,
)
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
    ``unanswered`` is a provider that setup signed in to and whose model has not
    answered yet. ``asked`` is what the user wants installed and has not connected,
    ``quiet`` what of it the start page is silent about; ``trying`` is the attempt that
    runs. ``offer_closed`` and ``approvals_later`` are questions that were put away,
    ``practice_sessions`` the files of the lessons.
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
    unanswered: str = ""
    asked: tuple[str, ...] = ()
    quiet: tuple[str, ...] = ()
    trying: str = ""
    offer_closed: bool = False
    approvals_later: bool = False
    practice_sessions: tuple[str, ...] = ()


def load() -> SetupState:
    """The stored state, or a fresh one when there is none."""
    try:
        data = json.loads(read_all(_file(), encoding="utf-8"))
    except FileNotFoundError:
        return SetupState()
    except (OSError, ValueError) as e:
        logger.warning("Setup state is unreadable", error=str(e))
        return SetupState()
    return _from_data(data)


def update(change: Callable[[SetupState], SetupState] | None = None, **values: Any):
    """Change the stored state under its lock and return the new one.

    Raises ``OSError`` when the stored one cannot be read, and leaves it.
    """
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
        state = _from_data(read_json_to_change(_file()))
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
        if isinstance(getattr(default, field.name), tuple) and isinstance(value, list):
            known[field.name] = tuple(str(item) for item in value)
        elif type(value) is type(getattr(default, field.name)):
            known[field.name] = value
    return SetupState(**known)


def _write(state: SetupState) -> None:
    write_json(_file(), asdict(state))


__all__ = ["SetupState", "load", "update"]
