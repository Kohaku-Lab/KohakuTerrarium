"""Find the creature a session-scoped client connection refers to."""

from collections.abc import Callable, Collection, Iterable
from functools import partial
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.creature.naming import as_member, root_id
from kohakuterrarium.terrarium.multi_node.names import is_here
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.routing import creatures_called, creatures_in

if TYPE_CHECKING:
    from kohakuterrarium.terrarium import TerrariumService
    from kohakuterrarium.terrarium.service.service import CreatureInfo

ANY_SESSION = "_"


def earlier_names(info: "CreatureInfo") -> tuple[str, ...]:
    """Return the names a client that missed a rename may still use."""
    return (
        getattr(info, "config_name", ""),
        *getattr(info, "former_names", ()),
    )


def pick_creature(
    creatures: "Iterable[CreatureInfo]", name_or_id: str, *, one_session: bool = True
) -> "CreatureInfo | None":
    """Match by id, then shown name, then earlier name or id, then ``root``.

    The id of an earlier run counts only when ``creatures`` are ``one_session``.

    An id that was also its creature's name means the one creature now shown
    under that name. ``root`` goes by the order ``creatures`` are given in.
    """
    joined = list(creatures)
    roster = sorted(joined, key=lambda info: info.creature_id)
    shown = [info for info in roster if info.name == name_or_id]
    earlier = [info for info in roster if name_or_id in earlier_names(info)]
    for info in roster:
        if info.creature_id == name_or_id:
            gave_up = info.name != name_or_id and info in earlier
            return shown[0] if gave_up and len(shown) == 1 else info
    if shown:
        return shown[0]
    if len(earlier) == 1:
        return earlier[0]
    if one_session and not earlier:
        had = [i for i in roster if name_or_id in getattr(i, "former_ids", ())]
        if len(had) == 1:
            return had[0]
    if name_or_id == "root":
        lead = root_id(
            as_member(i) for i in joined if getattr(i, "guest", None) is None
        )
        return next((info for info in roster if info.creature_id == lead), None)
    return None


async def find_session_creature(
    service: "TerrariumService", session_id: str, name_or_id: str
) -> "CreatureInfo | None":
    """Return the session's own creature, or ``None``.

    A creature of another session is never returned, even when its id or name
    matches. :data:`ANY_SESSION` searches every session.
    """
    if session_id == ANY_SESSION:
        everywhere = await creatures_called(service, name_or_id)
        return pick_creature(everywhere, name_or_id, one_session=False)
    called = partial(pick_creature, name_or_id=name_or_id)
    return called(await _of_session(service, session_id, called))


async def find_spoken_to(
    service: "TerrariumService", session_id: str
) -> "CreatureInfo | None":
    """The creature of a session that a user talks to who names none."""
    found = await _of_session(service, session_id)
    residents = (one for one in found if getattr(one, "guest", None) is None)
    return pick_creature(found, "root") or next(residents, None)


async def _of_session(
    service: "TerrariumService",
    session_id: str,
    is_there: "Callable[[Collection[CreatureInfo]], Any]" = bool,
) -> "list[CreatureInfo]":
    """The creatures of a session, in the order of its own list; ``is_there`` is as
    for :func:`creatures_in`."""
    scope = record_of(service).team_of(service, session_id)
    # the order of the session's own list: this computer first, then graph by graph
    here = {graph_id for graph_id in scope if is_here(service, graph_id=graph_id)}
    return sorted(
        await creatures_in(service, scope, is_there),
        key=lambda info: (info.graph_id not in here, info.graph_id),
    )


__all__ = [
    "ANY_SESSION",
    "earlier_names",
    "find_session_creature",
    "find_spoken_to",
    "pick_creature",
]
