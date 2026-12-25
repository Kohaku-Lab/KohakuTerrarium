"""The starts of sessions that are under way in this process.

A stop or a deletion of its session ends one, see ``terrarium.engine.arrivals``. A
session is on the live list from the moment its file is made. Until its start is
over, its row has ``starting`` = {boot, comes_back}, by which ``live.unfinished``
clears up a file in which the start did not even get to the creatures.
"""

from collections.abc import Awaitable, Callable, Collection, Coroutine, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.session.files import session_key
from kohakuterrarium.studio.sessions.live.registry import live_sessions, path_key
from kohakuterrarium.terrarium.engine.arrivals import Arrival, part_of

T = TypeVar("T")


@dataclass(eq=False)
class _Start(Arrival):
    """The start of a session, and the files it made: whether each of them was opened."""

    comes_back: bool = True
    made: dict[str, bool] = field(default_factory=dict)


def _current() -> _Start | None:
    return next((one for one in part_of() if isinstance(one, _Start)), None)


async def as_start(
    engine: Any,
    work: Coroutine[Any, Any, T],
    undo: Callable[[T], Awaitable[None]],
    *,
    comes_back: bool = True,
) -> T:
    """Do ``work``, the start of a session, which clears up when it is cancelled.

    Without ``comes_back`` whoever starts it does so again by itself, and what is left
    of a cut one is not opened. ``undo`` takes back a session that nobody waits for any
    more. Raises :class:`~kohakuterrarium.errors.EndedMeanwhileError` when the session is
    stopped or deleted meanwhile.
    """
    start = _Start(comes_back=comes_back)
    with _files_of(start):
        return await engine.arrivals.run(work, undo, arrival=start)


async def end_starts(engine: Any, paths: Collection[str | Path], how: str) -> bool:
    """End the starts that made one of these session files; whether there was one.

    They clear up first. ``how`` tells who started them what became of the session.
    """
    keys = {session_key(path) for path in paths}

    def made_one(start: Arrival) -> bool:
        made = start.made if isinstance(start, _Start) else ()
        return not keys.isdisjoint(map(session_key, made))

    return await engine.arrivals.end(made_one, how)


@contextmanager
def _files_of(start: _Start) -> Iterator[None]:
    """The files that ``start`` makes are on the live list as such until it is over."""
    try:
        yield
    finally:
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
    start.graphs.add(session_id)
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


__all__ = ["as_start", "end_starts", "file_made", "store_opened"]
