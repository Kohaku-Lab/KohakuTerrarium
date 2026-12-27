"""Which saved sessions this server still brings back, and which another KT has open."""

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.session.reasons import said_in_all
from kohakuterrarium.api.caller.session_folders import SessionFolders
from kohakuterrarium.session import run_state
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.store.lifecycle.lock import is_open_elsewhere
from kohakuterrarium.studio.persistence.viewer.paths import resolve_session_path
from kohakuterrarium.studio.sessions.live import live_sessions, path_key
from kohakuterrarium.studio.sessions.live.registry import (
    hosted_by_another_server,
    port_of,
)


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

    ``former_ends`` is set in one that the KT before this one has not closed yet.
    One that another KT process has open gets ``elsewhere``; those that failed say why
    in ``return_failed``. One that ran in a server with another port, which alone brings
    it back, has that as ``of_port``. ``rows`` have the ``name`` of a session of
    ``folders`` (requires blocking).
    """
    listed = {path_key(folder) for folder, _owner in folders.listed()}
    known = {
        normalize_session_stem(Path(row["path"])): row
        for row in live_sessions().rows()
        if path_key(row.get("session_dir") or "") in listed and not is_back(row)
    }
    failed = {name: row for name, row in known.items() if _failed_now(row)}
    ours = {name for name, row in known.items() if not hosted_by_another_server(row)}
    waiting = ours - failed.keys() if is_restoring(app) else ()
    for row in rows:
        why = failed.get(row.get("name"))
        if why is not None and row.get("stop_reason"):
            row["return_failed"] = {
                "error": why["failed"],
                "said": said_in_all(why["failed"]),
                "again_at": None,
                "path": why["path"],
            }
        left = row.get("stop_reason") in (run_state.STOP_CRASH, run_state.STOP_SHUTDOWN)
        if left and row.get("name") in waiting:
            row["stop_reason"] = run_state.STOP_COMING
            if _is_held(known[row["name"]]):
                row["former_ends"] = True
        elif row.get("stop_reason") == run_state.STOP_CRASH:
            path = _file_of(folders, row.get("name") or "")
            if path is not None and is_open_elsewhere(path):
                row["stop_reason"] = run_state.STOP_ELSEWHERE
                continue
        ran = known.get(row.get("name"))
        if left and ran is not None and hosted_by_another_server(ran):
            row["of_port"] = port_of(ran)


def names_open_elsewhere(folders: SessionFolders, names: Iterable[str]) -> set[str]:
    """Those sessions of ``names`` that another process has open (requires blocking)."""
    files = {name: _file_of(folders, name) for name in names}
    return {name for name, file in files.items() if file and is_open_elsewhere(file)}


def _file_of(folders: SessionFolders, name: str) -> Path | None:
    found = (
        resolve_session_path(name, folder, partial=False)
        for folder, _owner in folders.listed()
    )
    return next((path for path in found if path is not None), None)


def _is_held(row: dict) -> bool:
    """Whether a live row that waits is still open in the process that ran it before."""
    begun = run_state.is_this_boot(row.get("coming"))
    return not begun and is_open_elsewhere(row["path"])


def _failed_now(row: dict) -> bool:
    return bool(row.get("failed")) and run_state.is_this_boot(row.get("claimed_by"))


__all__ = ["is_back", "is_restoring", "names_open_elsewhere", "say_coming"]
