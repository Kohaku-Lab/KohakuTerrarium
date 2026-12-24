"""Creature ids kept free for the starts and resumes that are running."""

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.routing import (
    cached_ids,
    graph_members,
    ids_elsewhere,
)
from kohakuterrarium.terrarium.recipe.identity import recipe_ids, resumed_ids

# From the ids that are taken, the ids a worker will give out.
ChooseIds = Callable[[set[str]], Iterable[str]]


class IdClaim:
    """The ids of one start or resume, which every other one leaves alone."""

    def __init__(self, service: object, running: "list[IdClaim]") -> None:
        self.ids: set[str] = set()
        # Ids of the claims that ended while this one was open.
        self.ended: set[str] = set()
        # The saved sessions it brings back; none of their copies is stopped meanwhile.
        self.resumes: set[str] = set()
        # Those of them that a worker is starting, each with that worker.
        self.adopting: set[tuple[str, str]] = set()
        self._service = service
        self._running = running

    async def take(
        self, node_id: str, choose: ChooseIds, *, resumes: str = ""
    ) -> set[str]:
        """Claim the ids for ``node_id``; return those its worker must avoid.

        A session that is resumed gets its ids back, whichever worker had them.
        """
        if resumes:
            self.resumes.add(resumes)
            self.adopting.add((node_id, resumes))
            record_of(self._service).adopting.add((node_id, resumes))
        taken = await ids_elsewhere(self._service, node_id)
        taken -= graph_members(self._service, resumes)
        taken |= record_of(self._service).ids_away(without=(resumes,))
        taken |= self.ended
        for claim in self._running:
            if claim is not self:
                taken |= claim.ids
        own = self.ids
        self.ids = own | set(
            choose(
                taken
                | own
                | cached_ids(self._service) - graph_members(self._service, resumes)
            )
        )
        return taken | own


@contextmanager
def claim_ids(service: object) -> Iterator[IdClaim]:
    """Open the claim of one start or resume; it ends with the block."""
    running = getattr(service, "_id_claims", [])
    claim = IdClaim(service, running)
    running.append(claim)
    try:
        yield claim
    finally:
        running.remove(claim)
        record_of(service).adopting -= claim.adopting
        for other in running:
            other.ended |= claim.ids


def ids_taken(service: Any, *, resumes: str = "") -> list[str]:
    """The creature ids of other machines, which this computer must not give out.

    The ids of the saved session ``resumes`` are its own again, whoever had them.
    """
    if not hasattr(service, "_id_claims"):
        return []
    taken = cached_ids(service, without=service.node_id)
    taken |= record_of(service).ids_away(without=(resumes,))
    taken = taken.union(*(claim.ids for claim in service._id_claims))
    return sorted(taken - graph_members(service, resumes))


def choose_for_recipe(names: Iterable[str]) -> ChooseIds:
    """The ids a worker gives the creatures of a recipe."""
    return lambda taken: recipe_ids(names, taken).values()


def choose_for_saved(path: Path) -> ChooseIds:
    """The ids a worker gives the creatures of a saved session. Reads the file."""
    meta = read_session_meta(path, keys=(MANIFEST_KEY, "agents"))
    raw = meta.get(MANIFEST_KEY)
    if raw is None:
        return choose_for_recipe(tuple(meta.get("agents") or ()))
    # Its worker reads the rest of the manifest, which may be of a newer version.
    members = raw["creatures"]
    saved = {item["creature_id"]: item["name"] for item in members}
    former = {item["creature_id"]: item.get("former_ids", ()) for item in members}
    return lambda taken: resumed_ids(saved, former, taken).values()
