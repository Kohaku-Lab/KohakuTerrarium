"""``files.undo``: take back what a creature changed in files of this machine."""

import asyncio
from typing import Any

from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.studio.node.files import access
from kohakuterrarium.terrarium.creature.undone import (
    describe,
    note_undone,
    undone_keys,
)
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.service.open_folders import CallerPlaces
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.file.text.taking_back import places_of, take_all_back

_THERE = "kohakuterrarium.hypha.there.files:take_back"


@node_op("files.undo")
async def undo(
    service: LocalTerrariumService,
    *,
    creature_id: str,
    changes: list[dict[str, Any]],
    again: bool,
    texts: dict[str, str],
    private_closed: bool,
    here: CallerPlaces | None = None,
) -> dict[str, Any]:
    """Take back ``changes``, given oldest first, or make them ``again``.

    A change is one as a tool result holds it, with ``only`` for some of its places
    and ``by`` for the sub-agent that made it. ``texts`` are unsaved texts of an
    editor by path: a place is taken back in both or not at all. The answer has
    ``done`` (keys of places), ``refused`` (``key``, ``path``, ``reason``) and
    ``texts``, the new unsaved ones; null for a file that is gone.
    """
    creature = service.engine.get_creature(creature_id)
    check = access.checker(private_closed, "write", here)
    hands = hands_of(creature.agent)
    where = hands.place.base if hands else ""
    # A file of another computer has nothing to do with one of that name here.
    ours = [one for one in changes if str(one.get("at") or "") == where]
    if hands:
        found = await hands.ask(_THERE, changes=ours, texts=texts, again=again)
    else:
        found = await asyncio.to_thread(take_all_back, ours, texts, again, check)
    known = {key: place for one in ours for key, place in places_of(one).items()}
    keys = [place["key"] for place in found["done"] if place["key"] in known]
    note_undone(
        creature, [describe(**known[key], again=again) for key in keys], again=again
    )
    away = [
        {"key": key, "path": one["path"], "reason": "elsewhere"}
        for one in changes
        if one not in ours
        for key in places_of(one)
    ]
    return {**found, "refused": [*found["refused"], *away], "done": keys}


@node_op("files.undone")
async def undone(service: LocalTerrariumService, *, creature_id: str) -> list[str]:
    """The keys of the places that are taken back now."""
    return undone_keys(service.engine.get_creature(creature_id))


__all__ = ["undo", "undone"]
