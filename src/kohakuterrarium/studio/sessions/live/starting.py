"""The starts of sessions that are under way in this process.

A session is on the live list from the moment its file is made. Until its start is
over, its row has ``starting`` = {boot, comes_back} and its file
``meta["unfinished_start"]``, with what a session that is opened again still needs:
:func:`unfinished_start` reads it there, and ``live.unfinished`` clears up a file in
which the start did not even get to the creatures.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.studio.sessions.live.registry import live_sessions, path_key
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

START_KEY = "unfinished_start"


@dataclass
class _Start:
    """One start: whom it asks, and the files it made with their open stores."""

    watched: bool
    comes_back: bool
    made: dict[str, Any] = field(default_factory=dict)
    over: bool = False


_start: ContextVar[_Start | None] = ContextVar("session_start", default=None)


def _current() -> _Start | None:
    # Tasks of a creature keep the context they were made in.
    start = _start.get()
    return None if start is None or start.over else start


@contextmanager
def starting(*, watched: bool, comes_back: bool = True) -> Iterator[None]:
    """The files made in here belong to a start that is over when this ends.

    ``watched`` is whether a person sees the session. Without ``comes_back`` whoever
    starts it does so again by itself, and what is left of a cut one is not opened.
    """
    start = _Start(watched, comes_back)
    token = _start.set(start)
    try:
        yield
    finally:
        start.over = True
        _start.reset(token)
        for path, store in start.made.items():
            if store is None or not Path(path).exists():
                live_sessions().remove(path)
                continue
            live_sessions().update(path, starting=None)
            clear_start(store)


def file_made(session_id: str, path: str | Path, session_dir: str | Path) -> None:
    """A start is about to make the session file ``path`` (requires blocking)."""
    start = _current()
    if start is None:
        return
    start.made[str(path)] = None
    live_sessions().add(
        path,
        session_id=session_id,
        session_dir=str(session_dir),
        boot_id=run_state.BOOT_ID,
        server=run_state.SERVER_KEY,
        starting={"boot": run_state.BOOT_ID, "comes_back": start.comes_back},
    )


def store_opened(store: Any) -> None:
    """Note in a file that was just made that its start is not over (requires blocking)."""
    start = _current()
    if start is None:
        return
    for path in start.made:
        if path_key(path) == path_key(store.path):
            start.made[path] = store
            store.meta[START_KEY] = {"watched": start.watched}


def unfinished_start(store: Any) -> dict[str, Any] | None:
    """What a session still needs whose start was cut off; ``None`` for any other."""
    found = store.meta.get(START_KEY)
    return found if isinstance(found, dict) else None


def clear_start(store: Any) -> None:
    """The start of the session in ``store`` is over (requires blocking)."""
    try:
        if START_KEY in store.meta:
            del store.meta[START_KEY]
    except Exception as exc:  # noqa: BLE001 - a failed start closed it
        logger.debug("start mark not cleared", path=str(store.path), error=str(exc))


__all__ = [
    "START_KEY",
    "clear_start",
    "file_made",
    "starting",
    "store_opened",
    "unfinished_start",
]
