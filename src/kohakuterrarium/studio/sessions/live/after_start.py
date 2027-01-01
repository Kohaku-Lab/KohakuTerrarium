"""The sessions a node process brings back when it starts, and who was at work in it."""

import asyncio
from collections.abc import Collection
from pathlib import Path
from typing import Any

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.studio.persistence.resume.folders import saved_folders
from kohakuterrarium.studio.sessions.live.registry import live_sessions, path_key
from kohakuterrarium.studio.sessions.live.restore import (
    RefusalFor,
    restore_live_sessions,
    restore_row,
)
from kohakuterrarium.studio.sessions.live.run_classes import (
    INTERRUPTED,
    read_run_classes,
)
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.service.open_folders import closed_message
from kohakuterrarium.utils.limits import Limits
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

LEFT_OUT = (
    "The part of KohakuTerrarium that runs the creatures ended three times in a row "
    "while this session was at work. It stays closed until you open it again."
)

# The task of the node process that brings its sessions back; None before it starts.
_coming: asyncio.Task | None = None
# What came of each so far, and what is set once there is more or all are over.
_came: list[dict] = []
_news = asyncio.Event()


def rows_of(session_dir: str | Path) -> list[dict]:
    """The live sessions that are saved in ``session_dir`` (requires blocking)."""
    here = path_key(session_dir)
    return [
        row
        for row in live_sessions().rows()
        if row.get("session_dir") and path_key(row["session_dir"]) == here
    ]


def at_work(session_dir: str | Path, boot_id: str) -> set[str]:
    """The files of the sessions that ``boot_id`` left in the middle of something: a
    turn, their start or their coming back (blocking)."""
    found = set()
    for row in rows_of(session_dir):
        if boot_id in (row.get("coming"), (row.get("starting") or {}).get("boot")):
            found.add(path_key(row["path"]))
            continue
        try:
            classes = read_run_classes(row["path"], of_boot=boot_id)
        except Exception as exc:  # noqa: BLE001 - one file must not hide the others
            logger.warning("run records unreadable", path=row["path"], error=str(exc))
            continue
        if INTERRUPTED in classes.values():
            found.add(path_key(row["path"]))
    return found


def crashed(session_dir: str | Path, boot_id: str) -> set[str]:
    """Note in the live list that the node process ``boot_id`` ended while its server goes
    on; gives the files of :func:`at_work` (blocking)."""
    for row in rows_of(session_dir):
        if row.get("boot_id") == boot_id:
            live_sessions().update(row["path"], crashed=boot_id)
    return at_work(session_dir, boot_id)


def _refusal_under(limits: Limits | None) -> RefusalFor | None:
    if limits is None:
        return None

    def refusal(_session_dir: str, target: Path) -> str:
        folders = [folder for folder in saved_folders(target).values() if folder]
        if not any(limits.refusal(folder, "write") for folder in folders):
            return ""
        given = limits.scope.given
        return closed_message([*given["own"], *given["named"]])

    return refusal


def _note(outcome: dict) -> None:
    _came.append(outcome)
    _news.set()


async def _bring_back(
    service: Any, left_out: Collection[str], nudge: bool
) -> list[dict]:
    engine = service.engine
    rows = []
    for row in await asyncio.to_thread(rows_of, engine.session_dir):
        if path_key(row["path"]) in left_out:
            fields = {"failed": LEFT_OUT, "claimed_by": run_state.BOOT_ID}
            live_sessions().update(row["path"], **fields)
        # One that was left out before stays closed too.
        elif row.get("failed") != LEFT_OUT:
            rows.append(row)
    return await restore_live_sessions(
        lambda _session_dir: service,
        _refusal_under(engine.limits),
        rows=rows,
        nudge=nudge,
        came=_note,
    )


def bring_back(
    service: Any, *, left_out: Collection[str] = (), nudge: bool = True
) -> asyncio.Task:
    """Start to bring back what ran in this session dir, but for the files ``left_out``."""
    global _coming, _came, _news
    _came, _news = [], asyncio.Event()
    _coming = asyncio.create_task(_bring_back(service, left_out, nudge))
    _coming.add_done_callback(lambda _task, news=_news: news.set())
    return _coming


def still_coming() -> bool:
    """Whether sessions are being brought back at this moment."""
    return _coming is not None and not _coming.done()


@node_op("sessions.brought_back")
async def brought_back(service: Any) -> list[dict]:
    """What came of each session, once all are back."""
    return [] if _coming is None else await asyncio.shield(_coming)


@node_op("sessions.came_back")
async def came_back(service: Any, *, known: int) -> dict[str, Any]:
    """What came of further sessions than the first ``known``, once there are any, and
    whether all ``is_over``."""
    while still_coming() and len(_came) <= known:
        _news.clear()
        await _news.wait()
    if len(_came) <= known and _coming is not None:
        # It is over; what went wrong as a whole is told last.
        _coming.result()
    return {"outcomes": _came[known:], "is_over": not still_coming()}


@node_op("sessions.bring_one_back")
async def bring_one_back(service: Any, *, path: str) -> dict:
    """Bring back a session that failed to; the answer says what came of it."""
    row = await asyncio.to_thread(live_sessions().get, path)
    if row is None:
        return {"path": path, "status": "missing"}
    by_itself = row.get("failed") != LEFT_OUT
    return await restore_row(
        service,
        row,
        refusal_for=_refusal_under(service.engine.limits),
        nudge=by_itself,
        send_inputs=by_itself,
    )


__all__ = ["at_work", "bring_back", "crashed", "rows_of", "still_coming"]
