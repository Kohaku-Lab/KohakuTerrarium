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

    Those that failed to say why in ``return_failed``. They have the ``name`` of a
    session of ``folders`` (requires blocking).
    """
    listed = {path_key(folder) for folder, _owner in folders.listed()}
    known = {
        normalize_session_stem(Path(row["path"])): row
        for row in live_sessions().rows()
        if path_key(row.get("session_dir") or "") in listed and not is_back(row)
    }
    failed = {name: row for name, row in known.items() if _failed_now(row)}
    waiting = known.keys() - failed.keys() if is_restoring(app) else ()
    for row in rows:
        why = failed.get(row.get("name"))
        if why is not None and row.get("stop_reason"):
            row["return_failed"] = {
                "error": why["failed"],
                "again_at": None,
                "path": why["path"],
            }
        left = row.get("stop_reason") in (run_state.STOP_CRASH, run_state.STOP_SHUTDOWN)
        if left and row.get("name") in waiting:
            row["stop_reason"] = run_state.STOP_COMING


def _failed_now(row: dict) -> bool:
    return bool(row.get("failed")) and run_state.is_this_boot(row.get("claimed_by"))


__all__ = ["is_back", "is_restoring", "say_coming"]
