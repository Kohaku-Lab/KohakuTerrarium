"""What the last run of a saved session left, where the session is resumed.

Each creature's run record and what was typed and waited are rows of the ``state`` table,
which every copy of the session has.
"""

from collections.abc import Collection
from pathlib import Path

from kohakuterrarium.session.readonly.ends import has_more_than, saved_event_ends
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.run_state import (
    LASTING,
    LIFECYCLE_KEY,
    RUN_PREFIX,
    is_open,
    read_lifecycle,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.vault.io import key_text, scan_keys


def ended_with(copy: str | Path, ran_in: str | Path) -> bool:
    """Whether ``copy`` ends where the session ended that ran in the file ``ran_in``.

    False when it went on elsewhere since. A copy can have the last rows of a run that a
    killed process no longer wrote to its own file. Reads both files.
    """
    ran_in = current_file(ran_in)
    if not ran_in.is_file():
        return False
    run = _run_of(ran_in)
    if run and run == _run_of(copy):
        return True
    ends = saved_event_ends(ran_in)
    return ends is not None and not has_more_than(copy, ends)


def _run_of(path: str | Path) -> str | None:
    """The id of the process that ran the session of a file last."""
    meta = read_session_meta(path, keys=(LIFECYCLE_KEY,))
    return read_lifecycle(meta).get("boot_id")


def leave_open_turns(path: str | Path) -> Collection[str]:
    """Have a saved session not count the turns as cut off that another machine may end.

    Returns the creatures that had one. Requires blocking.
    """
    store = SessionStore(path)
    try:
        rows = map(key_text, scan_keys(store.state, RUN_PREFIX))
        turns = [key for key in rows if is_open(store.state.get(key))]
        for key in turns:
            kept = {name: store.state[key].get(name) for name in LASTING}
            store.state[key] = {**kept, "paused": bool(kept["paused"])}
    finally:
        store.close(update_status=False)
    return [key.removeprefix(RUN_PREFIX) for key in turns]


__all__ = ["ended_with", "leave_open_turns"]
