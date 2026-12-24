"""Which saved sessions this server is still bringing back after a restart."""

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.api.session_folders import SessionFolders
from kohakuterrarium.session import run_state
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.studio.sessions.live import live_sessions, path_key


def is_restoring(app: Any) -> bool:
    """Whether the server of ``app`` still brings back what ran before it."""
    task = getattr(app.state, "restore_task", None)
    return task is not None and not task.done()


def is_back(row: dict) -> bool:
    """Whether the session of a live row was brought back, or opened, since the start."""
    if row.get("failed") or run_state.is_this_boot(row.get("coming")):
        return False
    return any(
        run_state.is_this_boot(row.get(key)) for key in ("boot_id", "claimed_by")
    )


def say_coming(app: Any, folders: SessionFolders, rows: Iterable[dict]) -> None:
    """Give those of ``rows`` that wait to be brought back ``stop_reason`` ``coming``.

    They have the ``name`` of a session of ``folders`` (requires blocking).
    """
    if not is_restoring(app):
        return
    listed = {path_key(folder) for folder, _owner in folders.listed()}
    waiting = {
        normalize_session_stem(Path(row["path"]))
        for row in live_sessions().rows()
        if path_key(row.get("session_dir") or "") in listed
        and not is_back(row)
        and not _failed_now(row)
    }
    for row in rows:
        left = row.get("stop_reason") in (run_state.STOP_CRASH, run_state.STOP_SHUTDOWN)
        if left and row.get("name") in waiting:
            row["stop_reason"] = run_state.STOP_COMING


def _failed_now(row: dict) -> bool:
    return bool(row.get("failed")) and run_state.is_this_boot(row.get("claimed_by"))


__all__ = ["is_back", "is_restoring", "say_coming"]
