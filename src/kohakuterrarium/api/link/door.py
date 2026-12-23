"""Find the session a guest was invited to, seat it there and pass its requests on."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.host_paths import user_paths
from kohakuterrarium.api.auth.users import get_user_by_id
from kohakuterrarium.api.caller_limits import limits_of_account
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.link.keys import Link, LinkKeys
from kohakuterrarium.errors import ConflictError, NotFoundError

if TYPE_CHECKING:
    from kohakuterrarium.api.auth.models import User
    from kohakuterrarium.terrarium.service.service import TerrariumService


class GuestRefusedError(Exception):
    """The code or key opens nothing; the text says what to do."""


_NO_KEY = "This key is not valid any more. Ask the user for a new invitation."
_NO_CODE = "This code is not valid: it was used or is older than 10 minutes. Ask the user for a new one."
_SENT_AWAY = "You were removed from this session. Ask the user for a new invitation."
_NOT_OPEN = "The session is not open now. Try again when the user has opened it."


@dataclass(frozen=True)
class OpenSession:
    """A live graph as a guest needs to know it."""

    graph_id: str
    session_name: str
    title: str
    residents: tuple[str, ...]
    guests: tuple[dict[str, Any], ...]


async def open_sessions(service: "TerrariumService") -> list[OpenSession]:
    """Every live graph the service hosts."""
    snapshot = await service.runtime_graph_snapshot()
    found = []
    for graph in snapshot.get("graphs", []):
        creatures = graph.get("creatures") or []
        found.append(
            OpenSession(
                graph_id=graph["graph_id"],
                session_name=graph.get("session_name") or "",
                title=graph.get("name") or graph["graph_id"],
                residents=tuple(
                    c["creature_id"] for c in creatures if not c.get("guest")
                ),
                guests=tuple(c for c in creatures if c.get("guest")),
            )
        )
    return found


async def find_open(service: "TerrariumService", link: Link) -> OpenSession | None:
    """The live graph of the session ``link`` belongs to, if it is open."""
    sessions = [s for s in await open_sessions(service) if s.residents]
    for session in sessions:
        if any(g["creature_id"] == link.guest_id for g in session.guests):
            return session
    for session in sessions:
        if session.graph_id == link.graph_id:
            return session
    return next(
        (s for s in sessions if s.session_name and s.session_name == link.session_name),
        None,
    )


def _owner(user_id: int | None) -> "User | None":
    if user_id is None:
        return None
    with connection() as conn:
        user = get_user_by_id(conn, user_id)
    if user is None or not user.is_active:
        raise GuestRefusedError(_NO_KEY)
    return user


@asynccontextmanager
async def _as_inviter(
    conn: HTTPConnection, link: Link
) -> "AsyncIterator[TerrariumService]":
    """The service of the account that invited the guest, with its limits in force."""
    owner = await asyncio.to_thread(_owner, link.user_id)
    with limits_of_account(user_paths(conn.app, owner), owner):
        yield get_service(conn, owner)


async def _seat(
    service: "TerrariumService", keys: LinkKeys, link: Link, name: str
) -> dict[str, Any]:
    session = await find_open(service, link)
    if session is None:
        raise ConflictError(_NOT_OPEN)
    others = await asyncio.to_thread(
        keys.of_session, session.graph_id, session.session_name, link.user_id
    )
    seat = await service.seat_guest(
        session.residents[0],
        guest_id=link.guest_id,
        name=name,
        privileged=link.privileged,
        avoid=[o.name for o in others if o.name and o.guest_id != link.guest_id],
    )
    if seat.get("dismissed"):
        await asyncio.to_thread(keys.forget, link.guest_id)
        raise GuestRefusedError(_SENT_AWAY)
    await asyncio.to_thread(
        keys.seated,
        link.guest_id,
        name=seat["name"],
        graph_id=seat["graph_id"],
        session_name=session.session_name,
    )
    return {**seat, "session": session.title, "privileged": link.privileged}


async def join(conn: HTTPConnection, code: str, name: str) -> dict[str, Any]:
    """Accept an invitation; returns the guest's key and its place."""
    keys = LinkKeys()
    accepted = await asyncio.to_thread(keys.accept, code)
    if accepted is None:
        raise GuestRefusedError(_NO_CODE)
    key, link = accepted
    try:
        async with _as_inviter(conn, link) as service:
            seat = await _seat(service, keys, link, name)
    except BaseException:
        await asyncio.to_thread(keys.give_back, code, link)
        raise
    return {"key": key, **seat}


async def _holder(keys: LinkKeys, key: str) -> Link:
    link = await asyncio.to_thread(keys.find, key)
    if link is None:
        raise GuestRefusedError(_NO_KEY)
    return link


async def call(
    conn: HTTPConnection, key: str, verb: str, body: dict[str, Any]
) -> dict[str, Any]:
    """Run one request of the guest who holds ``key``, seating it first if needed.

    ``leave`` also gives the key back.
    """
    keys = LinkKeys()
    link = await _holder(keys, key)
    if verb == "leave":
        await asyncio.to_thread(keys.forget, link.guest_id)
    async with _as_inviter(conn, link) as service:
        return await _request(service, keys, key, link, verb, body)


async def _request(
    service: "TerrariumService",
    keys: LinkKeys,
    key: str,
    link: Link,
    verb: str,
    body: dict[str, Any],
) -> dict[str, Any]:
    while True:
        try:
            return await service.guest_request(link.guest_id, verb=verb, body=body)
        except (NotFoundError, KeyError):
            if await service.get_creature_info(link.guest_id) is not None:
                raise
        if verb == "leave":
            return {"left": True}
        # The key may have been given back or taken away while the request ran.
        link = await _holder(keys, key)
        await _seat(service, keys, link, link.name)
