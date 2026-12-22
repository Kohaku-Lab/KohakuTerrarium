"""WebSocket that tells a page when one of its lists changed.

The page names the kinds it shows; the server reads them on a fixed beat with
the same functions the HTTP routes use, for the same user, and sends the kinds
whose answer differs. It carries no content: the page asks the normal route.

Wire format:

    client: {"watch": ["open_sessions", "session:<id>", ...]}   replaces the set
    server: {"type": "watching", "kinds": [...]}   accepted, changes are seen from here on
    server: {"type": "changed",  "kinds": [...]}   at most once per beat
    server: {"type": "alive"}                      after ALIVE_SECONDS of silence
"""

import asyncio
import hashlib
import json
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.auth.ws_auth import accept_with_auth_echo
from kohakuterrarium.api.deps import get_service, resolve_request_session_dir
from kohakuterrarium.api.routes.metrics import metrics_snapshot
from kohakuterrarium.api.routes.persistence.open_sessions import list_open_sessions
from kohakuterrarium.api.routes.persistence.projects import list_projects
from kohakuterrarium.api.routes.runtime_graph import runtime_graph_snapshot
from kohakuterrarium.api.routes.sessions_v2.active import (
    get_active_session,
    list_active_sessions,
)
from kohakuterrarium.api.routes.sessions_v2.drives import drive_principal, list_drives
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)
router = APIRouter()

BEAT_SECONDS = 4.0
ALIVE_SECONDS = 20.0
MAX_KINDS = 64
_MAX_KIND_LENGTH = 512


@dataclass(frozen=True)
class Caller:
    """Whose lists a socket watches, resolved like an HTTP request of that user."""

    websocket: WebSocket
    user: User | None
    session_dir: Path
    principal: tuple

    def service(self) -> TerrariumService:
        """The caller's service now; an account's engine can be replaced over time."""
        return get_service(self.websocket, self.user)


async def _runtime_graph(caller: Caller, _: str) -> Any:
    snapshot = await runtime_graph_snapshot(caller.service())
    return snapshot.get("graphs")


async def _active_sessions(caller: Caller, _: str) -> Any:
    return await list_active_sessions(caller.service())


async def _open_sessions(caller: Caller, _: str) -> Any:
    rows = await list_open_sessions(caller.session_dir, caller.service(), caller.user)
    for row in rows:
        # The server clock of the answer, not part of the turn.
        (row.get("turn") or {}).pop("now", None)
    return rows


async def _session(caller: Caller, session_id: str) -> Any:
    return await get_active_session(session_id, caller.service())


async def _drives(caller: Caller, session_id: str) -> Any:
    return await list_drives(
        session_id,
        status=None,
        kind=None,
        owner=None,
        assignee=None,
        mine=False,
        include_terminal=True,
        service=caller.service(),
        principal=caller.principal,
    )


async def _metrics(caller: Caller, _: str) -> Any:
    snapshot = await run_in_io_executor(metrics_snapshot, caller.service())
    return {key: value for key, value in snapshot.items() if key != "uptime_s"}


async def _projects(caller: Caller, _: str) -> Any:
    return await list_projects(True, caller.session_dir, caller.service(), caller.user)


@dataclass(frozen=True)
class Kind:
    """How to read one kind of list, every how many beats, and whether it names a session."""

    read: Callable[[Caller, str], Awaitable[Any]]
    beats: int = 1
    of_session: bool = False


KINDS: dict[str, Kind] = {
    "runtime_graph": Kind(_runtime_graph),
    "active_sessions": Kind(_active_sessions),
    "open_sessions": Kind(_open_sessions),
    "session": Kind(_session, of_session=True),
    "drives": Kind(_drives, beats=2, of_session=True),
    "metrics": Kind(_metrics, beats=2),
    "projects": Kind(_projects, beats=7),
}


def _split(name: str) -> tuple[Kind, str] | None:
    """The kind and session id ``name`` stands for, or None when it names neither."""
    base, colon, session_id = name.partition(":")
    kind = KINDS.get(base)
    if kind is None:
        return None
    valid = bool(session_id) if kind.of_session else not colon
    return (kind, session_id) if valid else None


def _wanted(message: Any) -> list[str]:
    """The kinds a client message asks for that this server knows, in order."""
    names = message.get("watch") if isinstance(message, dict) else None
    if not isinstance(names, list):
        return []
    known = [
        name
        for name in dict.fromkeys(n for n in names if isinstance(n, str))
        if len(name) <= _MAX_KIND_LENGTH and _split(name) is not None
    ]
    return known[:MAX_KINDS]


def _digest(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, default=str)
    return hashlib.blake2b(text.encode("utf-8", "replace"), digest_size=16).hexdigest()


async def _fingerprint(caller: Caller, name: str) -> str:
    """A short stand-in for what the kind's route answers now, refusals included.

    A list that cannot be read never equals its last reading, so the page goes
    back to asking the route on every beat.
    """
    kind, session_id = _split(name)
    try:
        return await run_in_io_executor(_digest, await kind.read(caller, session_id))
    except HTTPException as exc:
        return f"status:{exc.status_code}"
    except Exception as exc:
        logger.debug("Change check failed", kind=name, error=str(exc))
        return f"unread:{uuid.uuid4().hex}"


@router.websocket("/ws/changes")
async def changes(
    websocket: WebSocket,
    user: User | None = Depends(get_optional_user),
    session_dir: Path = Depends(resolve_request_session_dir),
    principal: tuple = Depends(drive_principal),
):
    """Tell the client which of the kinds it watches changed."""
    await accept_with_auth_echo(websocket)
    caller = Caller(websocket, user, session_dir, principal)
    messages: asyncio.Queue[str | None] = asyncio.Queue()
    reader = asyncio.create_task(_read(websocket, messages))
    try:
        await _run(websocket, caller, messages)
    except (WebSocketDisconnect, RuntimeError):
        # ``RuntimeError``: a send after the client left.
        pass
    finally:
        reader.cancel()


async def _read(websocket: WebSocket, messages: asyncio.Queue[str | None]) -> None:
    """Queue what the client sends; ``None`` once it is gone."""
    try:
        while True:
            messages.put_nowait(await websocket.receive_text())
    except (WebSocketDisconnect, RuntimeError, KeyError):
        # ``KeyError``: a binary frame, which this socket does not take.
        messages.put_nowait(None)


async def _run(
    websocket: WebSocket, caller: Caller, messages: asyncio.Queue[str | None]
) -> None:
    """Answer watch requests and report changes, beat by beat, until the client leaves."""
    loop = asyncio.get_running_loop()
    seen: dict[str, str] = {}
    beat = 0
    next_beat = loop.time() + BEAT_SECONDS
    last_sent = loop.time()
    while True:
        try:
            wait = max(0.0, next_beat - loop.time())
            message = await asyncio.wait_for(messages.get(), wait)
        except asyncio.TimeoutError:
            pass
        else:
            if message is None:
                return
            wanted = _wanted(_parse(message))
            seen = {
                name: seen.get(name) or await _fingerprint(caller, name)
                for name in wanted
            }
            await websocket.send_json({"type": "watching", "kinds": wanted})
            last_sent = loop.time()
            continue
        beat += 1
        changed = []
        for name in seen:
            if beat % _split(name)[0].beats:
                continue
            current = await _fingerprint(caller, name)
            if current != seen[name]:
                seen[name] = current
                changed.append(name)
        if changed:
            await websocket.send_json({"type": "changed", "kinds": changed})
            last_sent = loop.time()
        elif loop.time() - last_sent >= ALIVE_SECONDS:
            await websocket.send_json({"type": "alive"})
            last_sent = loop.time()
        next_beat = loop.time() + BEAT_SECONDS


def _parse(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError:
        return None
