"""The graph records of a copied team: its creatures, with ids of their own."""

from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import Any

from kohakuterrarium.session.store.team.latecomers import graph_without
from kohakuterrarium.terrarium.creature.ids import _safe_creature_id
from kohakuterrarium.terrarium.creature.naming import saved_first_name
from kohakuterrarium.terrarium.graph.manifest import (
    GraphManifest,
    ManifestCreature,
    manifest_to_dict,
    parse_manifest,
    with_creature_ids,
)


def copied_team(
    parts: Mapping[str, tuple[Any, Any]], left_out: Iterable[Any] = ()
) -> dict[str, dict[str, Any]]:
    """The record of each part of a copy, by the name of the part.

    ``parts`` has the record in the copy, which names no creator on another machine, and
    the one it was copied from. The first team may run beside the copy, so no creature of
    the copy is known by an id that one of the first has or had. ``left_out`` are the
    records of parts that are not copied; nothing leads to their creatures any more.
    """
    there = {
        one["creature_id"] for copy, _ in parts.values() for one in copy["creatures"]
    }
    before = [*(first for _copy, first in parts.values()), *left_out]
    gone = [
        one
        for first in before
        for one in first["creatures"]
        if one["creature_id"] not in there
    ]
    copies = {
        name: parse_manifest(graph_without(_with_makers(copy, first), gone))
        for name, (copy, first) in parts.items()
    }
    firsts = {name: parse_manifest(first) for name, (_copy, first) in parts.items()}
    creatures = [one for part in copies.values() for one in part.creatures]
    ids = {one.creature_id: _safe_creature_id(_called(one)) for one in creatures}
    names = {one.creature_id: _called(one) for one in creatures}
    now = {old: ids[one.creature_id] for one in creatures for old in one.former_ids}
    now |= ids
    return {
        name: manifest_to_dict(
            _own_ids(with_creature_ids(copy, ids, names), firsts[name], now)
        )
        for name, copy in copies.items()
    }


def _with_makers(copy: Mapping[str, Any], first: Mapping[str, Any]) -> dict[str, Any]:
    """``copy`` with the creators on other machines that its channels had."""
    makers = {one["name"]: one.get("creator_elsewhere") for one in first["channels"]}
    channels = [
        {**one, "creator_elsewhere": makers.get(one["name"])}
        for one in copy["channels"]
    ]
    return {**copy, "channels": channels}


def _called(creature: ManifestCreature) -> str:
    return creature.display_name or creature.name


def _own_ids(
    copy: GraphManifest, first: GraphManifest, now: Mapping[str, str]
) -> GraphManifest:
    """``copy`` with its creators on other machines, and without the ids of before."""
    creators = {
        now.get(one.creature_id): now.get(one.parent_elsewhere)
        for one in first.creatures
    }
    makers = {one.name: now.get(one.creator_elsewhere) for one in first.channels}
    return replace(
        copy,
        creatures=tuple(
            replace(
                one,
                parent_elsewhere=creators.get(one.creature_id),
                created_name=_unlike(saved_first_name(one), one.name),
                former_ids=(),
            )
            for one in copy.creatures
        ),
        channels=tuple(
            replace(one, creator_elsewhere=makers.get(one.name))
            for one in copy.channels
        ),
    )


def _unlike(name: str, key: str) -> str | None:
    return None if name == key else name


__all__ = ["copied_team"]
