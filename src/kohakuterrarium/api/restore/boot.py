"""Restore the sessions that were running when the server last went down.

Runs once per app start as a background task, so startup never waits on it. Each
live-session row maps to the node that hosted it: the only one, or that of an account.
Where every caller needs an account, the sessions from before there were accounts are
those of the first administrator, and wait until there is one.
A node process brings its sessions back itself; here it is only asked how that went.
"""

import asyncio
from collections.abc import AsyncIterator, Callable, Collection, Iterator
from contextlib import ExitStack, asynccontextmanager, contextmanager
from functools import partial
from pathlib import Path
from typing import Any

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.api.deps import (
    _session_dir,
    get_service_legacy,
    has_accounts,
    needs_login,
)
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.accounts.first_admin import first_admin
from kohakuterrarium.api.auth.nodes.scopes import (
    AccountShutError,
    _user_session_dir,
    user_id_for_session_dir,
)
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.host_paths import user_paths
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.accounts.users import get_user_by_id
from kohakuterrarium.api.routes.persistence.resume.absent import bring_back
from kohakuterrarium.session.machines.holder import TEAM_KEY
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.identity.node_settings import runs_separate
from kohakuterrarium.studio.node.sessions.here import ask_here
from kohakuterrarium.studio.persistence.resume.folders import saved_folders
from kohakuterrarium.studio.persistence.viewer.paths import listing_folder
from kohakuterrarium.studio.sessions.live import live_sessions, path_key
from kohakuterrarium.studio.sessions.live.auto_resume import auto_resume_enabled
from kohakuterrarium.studio.sessions.live.registry import hosted_by_another_server
from kohakuterrarium.studio.sessions.live.restore import (
    drop_merged,
    folder_is_away,
    restore_live_sessions,
)

logger = get_logger(__name__)

# How often it is looked whether the folder of a session has come back.
AWAY_LOOK_S = 5.0


def service_resolver(app: Any):
    """Map a row's session directory to the service that restores it (None: not here)."""
    isolated = has_accounts(app.state)
    shared = path_key(_session_dir())

    def resolve(session_dir: str):
        if not session_dir:
            return None
        if isolated:
            matched, user_id = user_id_for_session_dir(session_dir)
            if not matched:
                return None
            if user_id is None and needs_login(app.state):
                first = first_admin()
                if first is None:
                    return None
                user_id = first.id
            try:
                return app.state.scopes.get_or_create(user_id).service
            except AccountShutError:
                return None
        if path_key(session_dir) == shared:
            return get_service_legacy()
        return None

    return resolve


def _new_home(app: Any) -> Callable[[dict], Path | None]:
    """The session folder a row of the shared folder changes to; None keeps its own."""
    shared = Path(_session_dir())

    def is_shared(folder: str | Path) -> bool:
        return path_key(folder) == path_key(shared)

    if not has_accounts(app.state):
        return lambda row: shared if is_shared(listing_folder(row["path"])) else None
    first = first_admin() if needs_login(app.state) else None
    if first is None:
        return lambda row: None
    own = _user_session_dir(first.id)
    return lambda row: own if is_shared(row.get("session_dir") or "") else None


def settle_rows(app: Any) -> list[str]:
    """Note which node has the sessions of the shared folder now (requires blocking).

    Only the list of what runs changes, no session file. Returns the files whose
    sessions have another node than before.
    """
    home_of, moved = _new_home(app), []
    for row in live_sessions().rows():
        if run_state.is_this_boot(row.get("boot_id")) or hosted_by_another_server(row):
            continue
        home = home_of(row)
        if home and path_key(home) != path_key(row.get("session_dir") or "."):
            live_sessions().update(row["path"], session_dir=str(home))
            moved.append(row["path"])
    return moved


@contextmanager
def _gathering(app: Any) -> Iterator[Callable[[str], Any]]:
    """As :func:`service_resolver`; the teams of each service it gives gather until
    the end.
    """
    find, marked = service_resolver(app), set()
    with ExitStack() as marks:

        def resolve(session_dir: str) -> Any:
            service = find(session_dir)
            if service is not None and id(service) not in marked:
                marked.add(id(service))
                marks.enter_context(record_of(service).gathers())
            return service

        yield resolve


@asynccontextmanager
async def _shown_whole(
    resolve: Callable[[str], Any], rows: list[dict] | None = None
) -> AsyncIterator[None]:
    """Until its team is known, list no session that is a part of one.

    ``rows`` are those that come back, without them all.
    """
    with ExitStack() as held:
        try:
            for row in await asyncio.to_thread(_parts_of_teams, rows):
                service = await asyncio.to_thread(resolve, row.get("session_dir") or "")
                if service is not None:
                    graphs = {str(row.get("session_id") or "")}
                    held.enter_context(record_of(service).assembles(graphs))
        except Exception:  # noqa: BLE001 - only the list shows more rows then
            logger.exception("the teams that come back are not known")
        yield


def _parts_of_teams(rows: list[dict] | None) -> list[dict]:
    parts = []
    for row in live_sessions().rows() if rows is None else rows:
        try:
            meta = read_session_meta(row["path"])
        except (OSError, ValueError):
            continue  # Whoever restores it says why.
        if len(meta.get(TEAM_KEY) or ()) > 1:
            parts.append(row)
    return parts


def folder_refusal(app: Any, session_dir: str, target: Path) -> str:
    """Why the session of a limited account may not come back in its saved folders."""
    auth = getattr(app.state, "auth_config", None)
    if not isinstance(auth, AuthConfig) or not auth.multi_user_enabled:
        return ""
    user = _user_of(session_dir)
    if user is None or not user.limited:
        return ""
    paths = user_paths(app, user)
    folders = [folder for folder in saved_folders(target).values() if folder]
    judged = paths.judge(folders)
    return judged.message if any(judged.refusals) else ""


async def _brought_back(resolve: Callable[[str], Any]) -> list[dict]:
    """Start the node process of every session that ran, and wait for their answers."""
    services = {}
    for row in await asyncio.to_thread(live_sessions().rows):
        service = await asyncio.to_thread(resolve, row.get("session_dir") or "")
        if service is not None:
            services[id(service)] = service
    answers = await asyncio.gather(
        *(ask_here(service, "sessions.brought_back") for service in services.values()),
        return_exceptions=True,
    )
    outcomes = []
    for answer in answers:
        if isinstance(answer, BaseException):
            logger.error("a node did not bring its sessions back", error=str(answer))
        else:
            outcomes += answer
    return outcomes


async def _rejoin_teams(resolve: Callable[[str], Any], restored: list[dict]) -> None:
    """Bring back the members on other machines of the sessions that came back."""
    for outcome in restored:
        path = Path(outcome["path"])
        row = live_sessions().get(path) or {}
        session_dir = row.get("session_dir") or str(listing_folder(path))
        service = await asyncio.to_thread(resolve, session_dir)
        if service is not None:
            await bring_back(service, path)
            record_of(service).assembling.discard(str(row.get("session_id") or ""))


def _user_of(session_dir: str | Path) -> User | None:
    _matched, user_id = user_id_for_session_dir(session_dir)
    if user_id is None:
        return None
    with connection() as conn:
        return get_user_by_id(conn, user_id)


async def restore_on_boot(app: Any) -> list[dict]:
    """Restore every live-session row an earlier boot left; outcomes go on ``app.state``."""
    with _gathering(app) as resolve:
        async with _shown_whole(resolve):
            try:
                if runs_separate():
                    outcomes = await _brought_back(resolve)
                else:
                    outcomes = await restore_live_sessions(
                        resolve, partial(folder_refusal, app)
                    )
            except Exception:  # noqa: BLE001 - the server starts all the same
                logger.exception("boot session restore failed")
                outcomes = []
            app.state.restore_outcomes = outcomes
            restored = [o for o in outcomes if o.get("status") == "restored"]
            await _rejoin_teams(resolve, restored)
    failed = [o for o in outcomes if o.get("status") == "failed"]
    if outcomes:
        logger.info(
            "Boot session restore done", restored=len(restored), failed=len(failed)
        )
    _wait_for_drives(app)
    return outcomes


def _away(app: Any) -> set[str]:
    """The files of the sessions that did not come back as their folder is not there."""
    return {one["path"] for one in app.state.restore_outcomes if one.get("away")}


def _wait_for_drives(app: Any) -> None:
    task = getattr(app.state, "away_task", None)
    if _away(app) and (task is None or task.done()):
        app.state.away_task = asyncio.create_task(bring_when_there(app))


async def bring_when_there(app: Any) -> None:
    """Bring back the sessions whose drive was not connected, once it is."""
    while waiting := _away(app):
        await asyncio.sleep(AWAY_LOOK_S)
        there = await asyncio.to_thread(_there_again, waiting)
        app.state.restore_outcomes = [
            one for one in app.state.restore_outcomes if one["path"] not in there
        ]
        # One that the user removed from the list or opened meanwhile is left alone.
        back = [path for path, waits in sorted(there.items()) if waits]
        for path in back:
            live_sessions().update(path, claimed_by=None)
        if back:
            await _bring_over(app, back, None)


def _there_again(waiting: Collection[str]) -> dict[str, bool]:
    """Which files need no more waiting, and whether their sessions are still to come."""
    waits = {path: _still_waits(live_sessions().get(path)) for path in waiting}
    return {
        path: still
        for path, still in waits.items()
        if not still or not folder_is_away(path)
    }


def _still_waits(row: dict | None) -> bool:
    return row is not None and not run_state.is_this_boot(row.get("boot_id"))


def _rows_of(user_ids: Collection[int]) -> list[str]:
    """The files of the sessions of these accounts that should run and do not."""
    return [
        row["path"]
        for row in live_sessions().rows()
        if user_id_for_session_dir(row.get("session_dir") or ".")[1] in user_ids
        and not run_state.is_this_boot(row.get("boot_id"))
    ]


async def take_over(app: Any, back: Collection[int] = ()) -> None:
    """Bring back what waited for the first administrator, once there is one, and the
    sessions of the accounts ``back``, which are active again.
    """
    moved = await asyncio.to_thread(settle_rows, app)
    if back:
        await app.state.scopes.all_stopped()
        moved += await asyncio.to_thread(_rows_of, back)
    if not moved or not auto_resume_enabled():
        return
    before = getattr(app.state, "restore_task", None)
    app.state.restore_task = asyncio.create_task(_bring_over(app, moved, before))
    await app.state.restore_task


async def bring_everything(app: Any) -> None:
    """Restore every session that should run and does not, of this server."""
    paths = [
        row["path"]
        for row in await asyncio.to_thread(live_sessions().rows)
        if not run_state.is_this_boot(row.get("boot_id"))
        and not hosted_by_another_server(row)
    ]
    await _bring_over(app, paths, None)


async def _bring_over(app: Any, moved: list[str], before: asyncio.Task | None) -> None:
    """Restore the sessions of the files ``moved`` once the restore ``before`` ended."""
    if before is not None:
        await asyncio.wait([before])
    rows = [row for path in moved if (row := live_sessions().get(path)) is not None]
    with _gathering(app) as resolve:
        async with _shown_whole(resolve, rows):
            if runs_separate():
                outcomes = await _brought_later(resolve, rows)
            else:
                outcomes = await restore_live_sessions(
                    resolve, partial(folder_refusal, app), rows=rows
                )
            known = {path_key(outcome["path"]) for outcome in outcomes}
            others = [
                outcome
                for outcome in app.state.restore_outcomes
                if path_key(outcome["path"]) not in known
            ]
            app.state.restore_outcomes = [*others, *outcomes]
            restored = [o for o in outcomes if o.get("status") == "restored"]
            await _rejoin_teams(resolve, restored)
    logger.info("Sessions came back to their account", restored=len(restored))
    _wait_for_drives(app)


async def _brought_later(resolve: Callable[[str], Any], rows: list[dict]) -> list[dict]:
    """Have a node process that may run already bring back these rows."""
    rows, outcomes = await asyncio.to_thread(drop_merged, rows)
    for row in rows:
        service = await asyncio.to_thread(resolve, row["session_dir"])
        if service is None:
            continue
        # What it brought back when it started is not brought back twice.
        found = {
            path_key(outcome["path"]): outcome
            for outcome in await ask_here(service, "sessions.brought_back")
        }
        before = found.get(path_key(row["path"]))
        outcomes.append(
            before
            if before is not None and not before.get("away")
            else await ask_here(service, "sessions.bring_one_back", path=row["path"])
        )
    return outcomes
