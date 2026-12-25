"""Keep the name of a team across machines while others join it."""

from collections.abc import AsyncIterator, Iterable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from kohakuterrarium.terrarium.session.joined_name import Named

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )


@dataclass(frozen=True)
class Stays:
    """The name that a team keeps, and the number of the newest order to call a session
    something when it was read: what was ordered after that goes before it."""

    named: Named
    read: int


class TeamNamer(Protocol):
    """Reads and gives the names of sessions, on whichever machine they are."""

    async def before(self, one: str, other: str, into: str) -> Stays | None:
        """The name two graphs keep when they join, ``into`` being one or none of them."""

    async def keep(self, stays: Stays, graph_id: str) -> None:
        """Call the team of ``graph_id`` so."""

    def calling(self, graph_id: str) -> AbstractAsyncContextManager[None]:
        """While a person calls ``graph_id`` something: no earlier name comes after it."""

    async def give(self, graph_id: str, name: str) -> None:
        """Call the rest of its team ``name``, which a person called ``graph_id``."""

    async def came_back(self, graph_ids: Iterable[str]) -> None:
        """Call sessions whose machine is there again as their team is called now."""

    def look(self) -> None:
        """See which sessions are not in a team any more."""


@asynccontextmanager
async def one_name(
    service: "MultiNodeTerrariumService",
    creature_id: str,
    other_id: str = "",
    *,
    graph: str = "",
    into: str | None = None,
) -> AsyncIterator[None]:
    """While two sessions become one: that of a creature, and that of another one.

    ``into`` is the one of the two whose session the other joins. Or the creature joins
    the session of ``graph``.
    """
    names = getattr(service, "team_names", None)
    before = None
    if names is not None:
        own = await service._creature_graph_id(creature_id)
        other = graph or await service._creature_graph_id(other_id)
        joined = other if graph or into == other_id else own if into else ""
        before = await names.before(own, other, joined) if own and other else None
    yield
    if before and (now := await service._creature_graph_id(creature_id)):
        await names.keep(before, now)


__all__ = ["Stays", "TeamNamer", "one_name"]
