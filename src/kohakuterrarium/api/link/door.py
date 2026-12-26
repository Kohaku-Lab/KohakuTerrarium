"""Find the session a guest was invited to, seat it there and pass its requests on."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, NamedTuple

from fastapi import HTTPException
from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.accounts.first_admin import first_admin
from kohakuterrarium.api.auth.accounts.users import get_user_by_id
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.dependencies import get_auth_config
from kohakuterrarium.api.auth.host_paths import host_paths_for
from kohakuterrarium.api.auth.nodes.open_sockets import RightsChangedError, open_sockets
from kohakuterrarium.api.caller.limits import limits_of_account
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.link.keys import Link, LinkKeys
from kohakuterrarium.api.symbionts.keeper import symbionts_of
from kohakuterrarium.errors import ConflictError, NotFoundError
from kohakuterrarium.terrarium.multi_node.cluster import is_absent
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.utils.deferred import deferred_module

if TYPE_CHECKING:
    from kohakuterrarium.api.auth.accounts.models import User
    from kohakuterrarium.terrarium.service.service import TerrariumService

symbiont = deferred_module("kohakuterrarium.studio.symbionts.symbiont")


class GuestRefusedError(Exception):
    """The code or key opens nothing; the text says what to do.

    With ``void`` it never will again.
    """

    def __init__(self, text: str, *, void: bool = True) -> None:
        super().__init__(text)
        self.void = void


_NO_KEY = (
    "You are not in KT any more: the user took you out, or the session is gone. "
    "Stop your work there. To come back you need a new invitation from the user."
)
_NO_CODE = (
    "This invitation was used already or is older than 10 minutes. Each one lets one "
    "agent in, once: ask the user for a new one."
)
_SENT_AWAY = "You were removed from this session. Ask the user for a new invitation."
_NOT_OPEN = "The session is not open now. Try again when the user has opened it."
_ACCOUNT_OFF = "The account that invited you is switched off."
_NO_ADMIN = "This KT has accounts now, but no administrator yet. Try again later."


@dataclass(frozen=True)
class OpenSession:
    """A live graph as a guest needs to know it."""

    graph_id: str
    session_name: str
    title: str
    residents: tuple[str, ...]
    guests: tuple[dict[str, Any], ...]
    # Those that have a place, also while they are away.
    known_guests: tuple[str, ...] = ()


async def find_among_open(
    service: "TerrariumService", pick: Callable[[list[OpenSession]], OpenSession | None]
) -> OpenSession | None:
    """What ``pick`` takes of the sessions that are open and have a creature.

    Before it is said that there is none, machines that answer late are waited for.
    """
    found = pick(_with_residents(await service.runtime_graph_snapshot()))
    if found is None and isinstance(service, MultiNodeTerrariumService):
        now = await service.runtime_graph_snapshot(now=True)
        found = pick(_with_residents(now))
    return found


def _with_residents(snapshot: dict[str, Any]) -> list[OpenSession]:
    found = []
    for graph in snapshot.get("graphs", []):
        creatures = [c for c in graph.get("creatures") or () if not is_absent(c)]
        found.append(
            OpenSession(
                graph_id=graph["graph_id"],
                session_name=graph.get("session_name") or "",
                title=graph.get("name") or graph["graph_id"],
                residents=tuple(
                    c["creature_id"] for c in creatures if not c.get("guest")
                ),
                guests=tuple(c for c in creatures if c.get("guest")),
                known_guests=tuple(graph.get("known_guests") or ()),
            )
        )
    return [session for session in found if session.residents]


class Inviter(NamedTuple):
    """The account that invited (``None`` without accounts), and its KT."""

    service: "TerrariumService"
    user: "User | None"


async def find_open(service: "TerrariumService", link: Link) -> OpenSession | None:
    """The live graph of the session ``link`` belongs to, if it is open."""
    return await find_among_open(service, lambda sessions: _place_of(link, sessions))


def _place_of(link: Link, sessions: list[OpenSession]) -> OpenSession | None:
    for session in sessions:
        if any(g["creature_id"] == link.guest_id for g in session.guests):
            return session
    for session in sessions:
        if session.graph_id == link.graph_id:
            return session
    for session in sessions:
        if session.session_name and session.session_name == link.session_name:
            return session
    # A merge while it was away gave its session another name.
    return next((s for s in sessions if link.guest_id in s.known_guests), None)


def _owned(conn: HTTPConnection, link: Link) -> Link:
    """``link`` with the account it works for, also one from before there were any."""
    config = get_auth_config(conn)
    if link.user_id is not None or not config.multi_user_enabled:
        return link
    # Without a login the sessions of nobody are open to everybody.
    if config.multi_user == "optional" and not link.whole_kt:
        return link
    first = first_admin()
    if first is None:
        raise GuestRefusedError(_NO_ADMIN, void=False)
    return replace(link, user_id=first.id)


def _owner(link: Link) -> "User | None":
    """The account that invited the guest; without it the key is void."""
    if link.user_id is None:
        return None
    with connection() as conn:
        user = get_user_by_id(conn, link.user_id)
    if user is None:
        LinkKeys().forget(link.guest_id)
        raise GuestRefusedError(_NO_KEY)
    if not user.is_active:
        raise GuestRefusedError(_ACCOUNT_OFF, void=False)
    return user


@asynccontextmanager
async def _as_inviter(
    conn: HTTPConnection, link: Link, named: Any = None
) -> AsyncIterator[Inviter]:
    """The account that invited the guest and its service, with its limits in force.

    Raises a 403 when a string in ``named`` is a path that account may not name.
    """
    owner = await asyncio.to_thread(_owner, link)
    paths = host_paths_for(conn, owner)
    refusal = await asyncio.to_thread(paths.names_refused_path, named)
    if refusal:
        raise HTTPException(403, paths.answer(refusal))
    with limits_of_account(paths, owner):
        yield Inviter(get_service(conn, owner), owner)


async def _seat(
    service: "TerrariumService", keys: LinkKeys, link: Link, name: str
) -> dict[str, Any]:
    session = await find_open(service, link)
    if session is None:
        raise ConflictError(_NOT_OPEN)
    others = await asyncio.to_thread(
        keys.of_session,
        session.graph_id,
        session.session_name,
        (link.user_id, None),
        session.known_guests,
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


async def _seat_manager(
    conn: HTTPConnection, inviter: Inviter, keys: LinkKeys, link: Link, name: str
) -> dict[str, Any]:
    seat = await symbionts_of(conn, inviter.user).ask(
        "seat", symbiont_id=link.guest_id, name=name
    )
    await asyncio.to_thread(
        keys.seated, link.guest_id, name=seat["name"], graph_id="", session_name=""
    )
    return {
        "guest_id": link.guest_id,
        "name": seat["name"],
        "cursor": seat["cursor"],
        "session": "the whole KT",
        "privileged": True,
        "whole_kt": True,
    }


async def join(conn: HTTPConnection, code: str, name: str) -> dict[str, Any]:
    """Accept an invitation; returns the guest's key and its place."""
    keys = LinkKeys()
    accepted = await asyncio.to_thread(keys.accept, code)
    if accepted is None:
        raise GuestRefusedError(_NO_CODE)
    key, link = accepted
    try:
        owned = await asyncio.to_thread(_owned, conn, link)
        async with _as_inviter(conn, owned) as inviter:
            if link.whole_kt:
                seat = await _seat_manager(conn, inviter, keys, owned, name)
            else:
                seat = await _seat(inviter.service, keys, owned, name)
    except BaseException:
        await asyncio.to_thread(keys.give_back, code, link)
        raise
    return {"key": key, **seat}


async def _holder(conn: HTTPConnection, keys: LinkKeys, key: str) -> Link:
    link = await asyncio.to_thread(keys.find, key)
    if link is None:
        raise GuestRefusedError(_NO_KEY)
    return await asyncio.to_thread(_owned, conn, link)


async def call(
    conn: HTTPConnection,
    key: str,
    read: Callable[[], Awaitable[tuple[str, dict[str, Any]]]],
) -> dict[str, Any]:
    """Run one request of the guest who holds ``key``, seating it first if needed.

    ``read`` gives the verb and its arguments; it is asked only for a good key.
    ``leave`` also gives the key back.
    """
    keys = LinkKeys()
    link = await _holder(conn, keys, key)
    verb, body = await read()
    if verb == "leave":
        await asyncio.to_thread(keys.forget, link.guest_id)
    if link.whole_kt:
        return await _manage(conn, keys, key, link, verb, body)
    while True:
        # Counted before the account is looked up, so that no change is missed.
        with _connection_of(conn, link) as connected:
            async with _as_inviter(
                conn, link, body if verb == "call" else None
            ) as inviter:
                service = inviter.service
                request = service.guest_request(link.guest_id, verb=verb, body=body)
                try:
                    if verb == "wait":
                        return await connected.unless_ended(request)
                    return await request
                except RightsChangedError:
                    unseated = False
                except (NotFoundError, KeyError):
                    if await service.get_creature_info(link.guest_id) is not None:
                        raise
                    unseated = True
                if verb == "leave":
                    return {"left": True}
                # The key may have been given back or taken away meanwhile.
                link = await _holder(conn, keys, key)
                if unseated:
                    await _seat(service, keys, link, link.name)


async def _manage(
    conn: HTTPConnection,
    keys: LinkKeys,
    key: str,
    link: Link,
    verb: str,
    body: dict[str, Any],
) -> dict[str, Any]:
    """Run one request of an agent that manages the whole KT."""
    while True:
        with _connection_of(conn, link) as connected:
            async with _as_inviter(
                conn, link, body if verb == "call" else None
            ) as inviter:
                symbionts = symbionts_of(conn, inviter.user)
                if verb == "leave":
                    await symbionts.ask("dismiss", symbiont_id=link.guest_id)
                    return {"left": True}
                request = symbionts.ask(
                    "request",
                    symbiont_id=link.guest_id,
                    name=link.name,
                    verb=verb,
                    body=body,
                )
                try:
                    if verb == "wait":
                        return await connected.unless_ended(request)
                    return await request
                except (RightsChangedError, symbiont.SymbiontGoneError):
                    # Its account, its engine or its key has changed.
                    link = await _holder(conn, keys, key)


def _connection_of(conn: HTTPConnection, link: Link) -> Any:
    """Count the request among the account's connections, which end with its rights."""
    return open_sockets(conn.app).of(link.user_id)
