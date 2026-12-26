"""Find the creature a session route is about, and read it where its records are."""

from collections.abc import Awaitable, Callable
from functools import partial
from typing import TypeVar

from fastapi import HTTPException

from kohakuterrarium.studio.attach.session_creature import earlier_names, pick_creature
from kohakuterrarium.studio.node.sessions.here import directory_of
from kohakuterrarium.studio.persistence.artifacts.kept_copy import (
    KeptCopy,
    copy_of_own,
    kept_copy,
)
from kohakuterrarium.terrarium.multi_node.own.held_up import unless_held_up
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.routing import (
    creatures_called,
    creatures_in,
    unheard_creature,
)
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.terrarium.service.node.unanswered import text_of
from kohakuterrarium.terrarium.service.service import TerrariumService

Answer = TypeVar("Answer")


async def machine_of(service: TerrariumService, creature_id: str) -> str:
    """The machine a creature runs on; ``_host`` is this server."""
    resolver = getattr(service, "_resolve_home", None)
    return (await resolver(creature_id) if resolver else None) or "_host"


async def resolve_connect_target_id(
    service: TerrariumService,
    name_or_id: str,
    session_id: str,
) -> str:
    """Allow an explicit runtime ID across graphs, never a name fallback."""
    try:
        creatures = await creatures_called(service, name_or_id)
    except Exception as exc:  # noqa: BLE001 — all service failures map to 503
        raise HTTPException(503, f"service unavailable: {text_of(exc)}") from exc
    for info in creatures:
        if info.creature_id == name_or_id:
            return info.creature_id
    return await resolve_creature_id(service, name_or_id, session_id, by_id=True)


async def resolve_creature_id(
    service: TerrariumService,
    name_or_id: str,
    session_id: str | None = None,
    *,
    by_id: bool = False,
    or_absent: bool = False,
) -> str:
    """Return the canonical creature identifier for an identifier or name.

    Exact identifiers take precedence over display names, except that an id which
    was also its creature's name means the creature now shown under that name,
    unless ``by_id``. Session-scoped callers
    must pass ``session_id`` so duplicate names in different sessions cannot resolve
    to the wrong transcript or runtime state. When its machine does not answer or is
    away, the error names the machine, or the creature is returned with
    ``or_absent``. Cluster scope includes worker-local
    graph identifiers; ``None`` retains global lookup for legacy callers. A creature
    outside the requested scope is treated as not found.
    """
    try:
        if session_id:
            scope = record_of(service).team_of(service, session_id)
            called = partial(pick_creature, name_or_id=name_or_id)
            creatures = await creatures_in(service, scope, called)
        else:
            creatures = await creatures_called(service, name_or_id)
    except Exception as exc:  # noqa: BLE001 — all service failures map to 503
        raise HTTPException(503, f"service unavailable: {text_of(exc)}") from exc

    named = [info.creature_id for info in creatures if info.name == name_or_id]
    for info in creatures:
        if info.creature_id == name_or_id:
            given_up = info.name != name_or_id and name_or_id in earlier_names(info)
            taken = given_up and not by_id and len(named) == 1
            return named[0] if taken else name_or_id
    # Name lookup remains within the requested session or cluster and must be unique.
    # A current name wins over one a renamed creature had earlier.
    matches = named or [
        info.creature_id for info in creatures if name_or_id in earlier_names(info)
    ]
    # An id of an earlier run means a creature only within its own session.
    if not matches and session_id:
        matches = [
            info.creature_id
            for info in creatures
            if name_or_id in getattr(info, "former_ids", ())
        ]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise HTTPException(
            409,
            f"creature name {name_or_id!r} is ambiguous in this session",
        )
    if isinstance(service, MultiNodeTerrariumService):
        if (one := unheard_creature(service, name_or_id, session_id)) is not None:
            if or_absent:
                return one.creature_id
            if one.connected:
                raise HTTPException(504, f"machine {one.node!r} does not answer")
            raise HTTPException(404, f"machine {one.node!r} is not connected")
    raise HTTPException(404, f"creature {name_or_id!r} not found")


async def place_to_read(
    service: TerrariumService, session_id: str, name: str
) -> tuple[str, KeptCopy | None]:
    """The id of a creature, and this server's copy of it while its machine is away."""
    try:
        return await resolve_creature_id(service, name, session_id), None
    except HTTPException:
        copy = await kept_copy(service, session_id, name)
        if copy is None:
            raise
        return copy.creature_id, copy


async def read_creature(
    service: TerrariumService,
    session_id: str,
    name: str,
    live: Callable[[str], Awaitable[Answer]],
    kept: Callable[[KeptCopy], Awaitable[Answer]],
) -> Answer:
    """What ``live`` tells of the creature with an id, or ``kept`` of its session file.

    The file answers while its machine is away and while the node process here is held up.
    """
    cid, copy = await place_to_read(service, session_id, name)
    if copy is not None:
        return await kept(copy)
    directory = directory_of(service)
    if directory is None or directory.creature(cid) is None:
        return await live(cid)

    async def saved() -> Answer | None:
        own = await copy_of_own(service, cid)
        return None if own is None else await kept(own)

    return await unless_held_up(directory, lambda: live(cid), saved)


__all__ = [
    "machine_of",
    "place_to_read",
    "read_creature",
    "resolve_connect_target_id",
    "resolve_creature_id",
]
