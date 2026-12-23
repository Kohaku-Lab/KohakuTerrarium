"""Restore the sessions that were running when the server last went down.

Runs once per app start as a background task, so startup never waits on it. Each
live-session row maps to the node that hosted it: the only one, or that of an account.
A node process brings its sessions back itself; here it is only asked how that went.
"""

import asyncio
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.api.deps import _session_dir, get_service_legacy, has_accounts
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.scopes import user_id_for_session_dir
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.host_paths import user_paths
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.auth.users import get_user_by_id
from kohakuterrarium.api.routes.persistence.resume.absent import bring_back
from kohakuterrarium.laboratory.node.settings import runs_separate
from kohakuterrarium.studio.node.sessions.here import ask_here
from kohakuterrarium.studio.persistence.saved_folders import saved_folders
from kohakuterrarium.studio.sessions.live import live_sessions, path_key
from kohakuterrarium.studio.sessions.live.restore import restore_live_sessions

logger = get_logger(__name__)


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
            return app.state.scopes.get_or_create(user_id).service
        if path_key(session_dir) == shared:
            return get_service_legacy()
        return None

    return resolve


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
        session_dir = path.parent
        if session_dir.name == "mirror":
            session_dir = session_dir.parent
        service = await asyncio.to_thread(resolve, str(session_dir))
        if service is not None:
            await bring_back(service, path)


def _user_of(session_dir: str | Path) -> User | None:
    _matched, user_id = user_id_for_session_dir(session_dir)
    if user_id is None:
        return None
    with connection() as conn:
        return get_user_by_id(conn, user_id)


async def restore_on_boot(app: Any) -> list[dict]:
    """Restore every live-session row an earlier boot left; outcomes go on ``app.state``."""
    with _gathering(app) as resolve:
        try:
            if runs_separate():
                await app.state.first_list.wait()
                outcomes = await _brought_back(resolve)
            else:
                outcomes = await restore_live_sessions(
                    resolve, partial(folder_refusal, app)
                )
        except Exception:  # noqa: BLE001 - boot restore must never take the server down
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
    return outcomes
