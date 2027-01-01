"""Restore the live-session list on server boot.

Each row left by an earlier boot is claimed, its creatures' run records are
read before anything starts, and the session is resumed in place; then the
stopped creatures are stopped again, the ones cut off mid-turn are told to
keep working when the server ended in order and else wait for the user, what was
typed and waited for a turn is given to its creature, and any whose tool or
sub-agent jobs the restart killed are told which. Drive
work recovers through the Drive runtime's own reconcile on creature start. A
row that fails keeps its error for the Lab to show with a Retry, also one whose
folder is not there.
"""

import asyncio
import os
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, Callable

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.errors import EndedMeanwhileError, SessionNotResumableError
from kohakuterrarium.session.files import session_key
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import (
    SUCCESSOR_KEY,
    current_file,
    merged_into,
    noted_file,
    resolve_resume_path,
)
from kohakuterrarium.session.resume.kept import bring_up_to_date
from kohakuterrarium.session.resume.opening import once_open
from kohakuterrarium.studio._runtime import host_engine_or_none
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.sessions.live.registry import (
    hosted_by_another_server,
    live_sessions,
    path_key,
)
from kohakuterrarium.studio.sessions.live.run_classes import (
    apply_run_classes,
    left_in_order,
    read_whole_run,
)
from kohakuterrarium.studio.sessions.live.unfinished import remove_unfinished
from kohakuterrarium.studio.sessions.registry import release_stale_store
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.computer import file_gone
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

practice_stays_closed = deferred(
    "kohakuterrarium.studio.setup.tutorial.kept:stays_closed"
)
# How long the process that ran a session before is waited for. It closes what it has within
# 30 s of the end of its server, or ends without that.
FORMER_ENDS_SECONDS = 45.0
_LOOK_SECONDS = 0.25
ServiceForDir = Callable[[str], Any]
# Why a session of this session dir may not come back from this file; empty when it may.
RefusalFor = Callable[[str, Path], str]


async def _target_of(path: str) -> Path:
    """The file a row resumes: the row's file, or the session a merge moved it into.

    One that somebody in this process is just opening, also to read it, is waited for.
    """
    return Path(await once_open(lambda: asyncio.to_thread(resolve_resume_path, path)))


def folder_is_away(path: str | Path) -> bool:
    """Whether the folder of a session is missing, or empty as one with nothing mounted.

    A session that is not in it was not deleted alone (requires blocking).
    """
    try:
        found = os.listdir(Path(path).parent)
    except OSError:
        return True
    # What KT itself makes there when it starts.
    return all(name.startswith(".kt-") for name in found)


async def _without_file(row: dict) -> dict:
    """What becomes of a row whose file is not there: it goes, unless a drive is away."""
    path = row["path"]
    if not await asyncio.to_thread(folder_is_away, path):
        live_sessions().remove(path)
        return {"path": path, "status": "missing"}
    why = str(file_gone(path))
    live_sessions().update(path, failed=why, claimed_by=run_state.BOOT_ID)
    return {"path": path, "status": "failed", "error": why, "away": True}


async def restore_row(
    service: Any,
    row: dict,
    target: Path | None = None,
    *,
    refusal_for: RefusalFor | None = None,
    nudge: bool = True,
    send_inputs: bool = True,
) -> dict:
    """Resume one live-session row; returns what happened to it.

    Without ``nudge``, and after a crash, a turn that was cut off waits for the user
    to continue it. What waited behind it is sent, or waits for the user too without
    ``send_inputs``.
    """
    registry = live_sessions()
    path = row["path"]
    if target is None:
        try:
            target = await _target_of(path)
        except FileNotFoundError:
            return await _without_file(row)
        except Exception as exc:  # noqa: BLE001
            registry.update(path, failed=str(exc), claimed_by=run_state.BOOT_ID)
            return {"path": path, "status": "failed", "error": str(exc)}
    if not target.is_file():
        return await _without_file(row)
    boot = run_state.BOOT_ID
    registry.update(path, claimed_by=boot, coming=boot, starting=None, failed=None)
    try:
        if refusal_for is not None:
            session_dir = row.get("session_dir") or ""
            refusal = await asyncio.to_thread(refusal_for, session_dir, target)
            if refusal:
                raise SessionNotResumableError(refusal)
        await asyncio.to_thread(bring_up_to_date, target)
        last_run = await asyncio.to_thread(read_whole_run, target)
        in_order = await asyncio.to_thread(left_in_order, target)
        session = await resume_session(service, target, restore_runs=False)
    except Exception as exc:  # noqa: BLE001 - recorded for the Lab's Retry
        if isinstance(exc, EndedMeanwhileError) and exc.how != "deleted":
            registry.remove(path)
            return {"path": path, "status": "dismissed"}
        logger.warning("session restore failed", path=str(target), error=str(exc))
        registry.update(path, failed=str(exc), coming=None)
        return {"path": path, "status": "failed", "error": str(exc)}
    registry.update(path, coming=None)
    engine = host_engine_or_none(service)
    store = engine and engine._session_stores.get(session.session_id)
    # Resuming may have converted the file, which gave it another name.
    if path_key(store.path if store else target) != path_key(path):
        registry.remove(path)
    applied = await apply_run_classes(
        engine,
        session.session_id,
        **last_run,
        nudge=nudge and in_order,
        send_inputs=send_inputs,
    )
    logger.info(
        "Session restored after restart",
        path=str(target),
        session_id=session.session_id,
        stopped=applied["stopped"],
        interrupted=applied["interrupted"],
        killed=applied["killed"],
    )
    return {
        "path": path,
        "status": "restored",
        "session_id": session.session_id,
        **applied,
    }


def _held_elsewhere(path: str) -> bool:
    """Whether a *different* live process holds the session's writer lock.

    Rows from this boot are filtered out before this runs, so a holder pid
    equal to ours can only be a store that was never closed. Reporting that as
    "held elsewhere" would strand the row forever — it would never resume, and
    the leaked handle would keep the file undeletable.
    """
    lock = FileLock(str(path) + ".lock")
    try:
        lock.acquire()
    except FileLockBusy:
        return lock.read_holder_pid() != os.getpid()
    except OSError:
        return False
    lock.release()
    return False


def _runs_now(row: dict | None) -> bool:
    return row is not None and row.get("boot_id") == run_state.BOOT_ID


def _running() -> set[str]:
    """The sessions that run in this process now, whoever opened them."""
    return {session_key(r["path"]) for r in live_sessions().rows() if _runs_now(r)}


def _forget_unless_running(path: str) -> None:
    """Drop the row of ``path``, another name of a session that has a row of its own."""
    if not _runs_now(live_sessions().get(path)):
        live_sessions().remove(path)


def _went_on_in(path: str) -> list[str]:
    """The keys of the sessions that the one at ``path`` went on in since it was merged.

    One that was deleted since does not count, nor what came after it.
    """
    found: list[str] = []
    file = current_file(path)
    while into := merged_into(read_session_meta(file, keys=(SUCCESSOR_KEY,))):
        file = current_file(noted_file(into, file.parent))
        if not file.is_file() or session_key(file) in found:
            break
        found.append(session_key(file))
    return found


def drop_merged(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """``rows`` without sessions that went on in one with a row, and what became of those.

    Requires blocking. A file that cannot be read keeps its row.
    """
    registry = live_sessions()
    known = {session_key(row["path"]) for row in registry.rows()}
    kept, outcomes = [], []
    for row in rows:
        try:
            merged = not known.isdisjoint(_went_on_in(row["path"]))
        except Exception as exc:  # noqa: BLE001 - restoring it tells what is wrong
            logger.debug("live row not looked at", path=row["path"], error=str(exc))
            merged = False
        if merged:
            registry.remove(row["path"])
            outcomes.append({"path": row["path"], "status": "merged"})
        else:
            kept.append(row)
    return kept, outcomes


async def _cleared_up(row: dict) -> bool:
    """Whether a session whose start was cut off is not to be opened: its row goes then."""
    start = row.get("starting")
    if not start:
        return False
    again = not start["comes_back"]
    removed = await asyncio.to_thread(
        remove_unfinished, row["path"], even_recorded=again
    )
    if removed or again:
        live_sessions().remove(row["path"])
    return removed or again


async def restore_live_sessions(
    service_for_dir: ServiceForDir,
    refusal_for: RefusalFor | None = None,
    *,
    rows: list[dict] | None = None,
    nudge: bool = True,
    came: Callable[[dict], None] = lambda _outcome: None,
) -> list[dict]:
    """Restore the rows an earlier boot left, every one or those of ``rows``.

    ``service_for_dir`` maps a row's session dir to its service; ``nudge`` is the one
    of :func:`restore_row`. Of several rows of one session, which may name files of
    different formats, one is restored; a session that runs already is left alone, here or
    in another program. ``came`` is called with each outcome as soon as it is known.
    """
    registry = live_sessions()
    left = [
        row
        for row in (registry.rows() if rows is None else rows)
        if run_state.BOOT_ID not in (row.get("claimed_by"), row.get("boot_id"))
        and not hosted_by_another_server(row)
    ]
    left, outcomes = await asyncio.to_thread(drop_merged, left)
    for outcome in outcomes:
        came(outcome)
    seen: set[str] = set()
    async for row in _let_go(left):
        outcome = await _bring_back(row, seen, service_for_dir, refusal_for, nudge)
        outcomes.append(outcome)
        came(outcome)
    return outcomes


async def _let_go(rows: list[dict]) -> AsyncIterator[dict]:
    """``rows`` without those that another program runs now.

    Those that the KT before this one has not closed yet come last, each once it has. One
    that it does not let go in time comes too, and opening it says why it cannot be.
    """
    held = []
    for row in rows:
        if not await asyncio.to_thread(_is_held, row["path"]):
            yield row
        elif await asyncio.to_thread(_ran_last_in, row):
            logger.info("the KT before this one still closes it", path=row["path"])
            held.append(row)
    until = time.monotonic() + FORMER_ENDS_SECONDS
    while held:
        await asyncio.sleep(_LOOK_SECONDS)
        waited = time.monotonic() > until
        for row in list(held):
            if waited or not await asyncio.to_thread(_is_held, row["path"]):
                held.remove(row)
                if await asyncio.to_thread(_ran_last_in, row):
                    yield row


def _is_held(path: str) -> bool:
    """:func:`_held_elsewhere`; False without a look when the folder is not there, as
    a look would make it."""
    return not folder_is_away(path) and _held_elsewhere(path)


def _ran_last_in(row: dict) -> bool:
    """Whether nobody has opened the session since the process that ``row`` names."""
    try:
        meta = read_session_meta(row["path"], keys=(run_state.LIFECYCLE_KEY,))
    except Exception as exc:  # noqa: BLE001 - restoring it tells what is wrong
        logger.debug("live row not looked at", path=row["path"], error=str(exc))
        return True
    return run_state.read_lifecycle(meta).get("boot_id") == row.get("boot_id")


async def _bring_back(
    row: dict,
    seen: set[str],
    service_for_dir: ServiceForDir,
    refusal_for: RefusalFor | None,
    nudge: bool,
) -> dict:
    """What came of ``row``; ``seen`` has the sessions that came back before it."""
    path = row["path"]
    if live_sessions().get(path) is None:
        # Stopped or deleted while others came back.
        return {"path": path, "status": "dismissed"}
    if await asyncio.to_thread(folder_is_away, path):
        return await _without_file(row)
    if await _cleared_up(row):
        return {"path": path, "status": "never_started"}
    try:
        target = await _target_of(path)
    except FileNotFoundError:
        return await _without_file(row)
    except Exception as exc:  # noqa: BLE001
        live_sessions().update(path, failed=str(exc), claimed_by=run_state.BOOT_ID)
        return {"path": path, "status": "failed", "error": str(exc)}
    if await asyncio.to_thread(practice_stays_closed, target):
        live_sessions().remove(path)
        return {"path": path, "status": "practice_over"}
    key = session_key(target)
    if key in seen or key in _running():
        if path_key(path) != path_key(target):
            _forget_unless_running(path)
        return {"path": path, "status": "merged"}
    seen.add(key)
    service = service_for_dir(row.get("session_dir") or "")
    if service is None:
        return {"path": path, "status": "skipped"}
    release_stale_store(service, path)
    return await restore_row(service, row, target, refusal_for=refusal_for, nudge=nudge)
