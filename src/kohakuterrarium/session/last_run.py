"""What only the file a session ran in knows of its last run.

The copy that another machine keeps has the history. What each creature was doing, what
was typed and waited, and which killed jobs were told stays in the ``state`` of the file.
"""

from pathlib import Path
from typing import Any

from kohakuterrarium.session.job_reaper import REAPED_PREFIX
from kohakuterrarium.session.readonly.ends import has_more_than, saved_event_ends
from kohakuterrarium.session.resume.target import current_file
from kohakuterrarium.session.run_state import RUN_PREFIX
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.typed_inputs import TYPED_PREFIX
from kohakuterrarium.session.vault.io import key_text, scan_keys


def carry_last_run(ran_in: str | Path, copy: str | Path) -> bool:
    """Give ``copy`` what the file ``ran_in`` alone knows (requires blocking).

    False, and nothing is changed, when the session went on elsewhere since.
    """
    ran_in = current_file(ran_in)
    ends = saved_event_ends(ran_in) if ran_in.is_file() else None
    if ends is None or has_more_than(copy, ends):
        return False
    rows = _rows_of(ran_in)
    store = SessionStore(copy)
    try:
        for key, value in rows.items():
            store.state[key] = value
    finally:
        store.close(update_status=False)
    return True


def _rows_of(path: Path) -> dict[str, Any]:
    store = SessionStore.open_readonly(path)
    try:
        return {
            key_text(key): store.state[key]
            for prefix in (RUN_PREFIX, TYPED_PREFIX, REAPED_PREFIX)
            for key in scan_keys(store.state, prefix)
        }
    finally:
        store.close(update_status=False)


__all__ = ["carry_last_run"]
