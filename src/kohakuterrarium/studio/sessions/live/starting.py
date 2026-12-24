"""The starts of sessions that are under way in this process.

A session is on the live list from the moment its file is made. Until its start is
over, its row has ``starting`` = {boot, comes_back}, by which ``live.unfinished``
clears up a file in which the start did not even get to the creatures.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.studio.sessions.live.registry import live_sessions, path_key


@dataclass
class _Start:
    """One start, and the files it made: whether each of them was opened."""

    comes_back: bool
    made: dict[str, bool] = field(default_factory=dict)
    over: bool = False


_start: ContextVar[_Start | None] = ContextVar("session_start", default=None)


def _current() -> _Start | None:
    # Tasks of a creature keep the context they were made in.
    start = _start.get()
    return None if start is None or start.over else start


@contextmanager
def starting(*, comes_back: bool = True) -> Iterator[None]:
    """The files made in here belong to a start that is over when this ends.

    Without ``comes_back`` whoever starts it does so again by itself, and what is left
    of a cut one is not opened.
    """
    start = _Start(comes_back)
    token = _start.set(start)
    try:
        yield
    finally:
        start.over = True
        _start.reset(token)
        for path, opened in start.made.items():
            if opened and Path(path).exists():
                live_sessions().update(path, starting=None)
            else:
                live_sessions().remove(path)


def file_made(session_id: str, path: str | Path, session_dir: str | Path) -> None:
    """A start is about to make the session file ``path`` (requires blocking)."""
    start = _current()
    if start is None:
        return
    start.made[str(path)] = False
    live_sessions().add(
        path,
        session_id=session_id,
        session_dir=str(session_dir),
        boot_id=run_state.BOOT_ID,
        server=run_state.SERVER_KEY,
        starting={"boot": run_state.BOOT_ID, "comes_back": start.comes_back},
    )


def store_opened(path: str | Path) -> None:
    """The session file ``path`` is open; a start that made it has something to keep."""
    start = _current()
    for made in start.made if start is not None else ():
        if path_key(made) == path_key(path):
            start.made[made] = True


__all__ = ["file_made", "starting", "store_opened"]
