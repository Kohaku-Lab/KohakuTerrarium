"""What a recipe asks of its team and the team does not have."""

from collections.abc import Iterable, Iterator, Mapping
from typing import Any

from kohakuterrarium.core.config.check.notes import close_to
from kohakuterrarium.core.output_wiring import ROOT_TARGET
from kohakuterrarium.terrarium.config import TerrariumConfig
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.graph.topology import GraphTopology
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _hint(word: str, known: Iterable[str]) -> str:
    meant = close_to(word, known)
    return f"; did you mean {meant!r}?" if meant else ""


def _channel_gaps(config: TerrariumConfig, channels: Iterable[str]) -> Iterator[str]:
    for member in config.creatures:
        named = {"listen": member.listen_channels, "can_send": member.send_channels}
        for key, names in named.items():
            for name in dict.fromkeys(names):
                if name not in channels:
                    yield (
                        f"`creatures.{member.name}.channels.{key}` names the channel "
                        f"{name!r}, which the recipe does not declare"
                        f"{_hint(name, channels)}"
                    )


def _creator_gaps(config: TerrariumConfig) -> Iterator[str]:
    known = [member.name for member in config.creatures]
    known += ["root"] if config.root is not None else []
    named = [(f"creatures.{one.name}.parent", one.parent) for one in config.creatures]
    named += [(f"channels.{one.name}.creator", one.creator) for one in config.channels]
    for key, name in named:
        if name and name not in known:
            yield (
                f"`{key}` names the creature {name!r}, which the recipe does not "
                f"declare{_hint(name, known)}"
            )


def _wire_gaps(
    added: list[Creature],
    team: list[Creature],
    resolver: Any,
) -> Iterator[str]:
    names = {creature.name for creature in team}
    # Only a team that was there before can have members on other machines.
    elsewhere = len(team) > len(added)
    if any(creature.is_privileged for creature in team):
        names.add(ROOT_TARGET)
    for creature in added:
        entries = getattr(creature.agent.config, "output_wiring", None) or ()
        for target in dict.fromkeys(entry.to for entry in entries):
            if resolver.reaches(target, creature.creature_id, elsewhere=elsewhere):
                continue
            wired = f"The output of {creature.name!r} is wired to {target!r}"
            if target == ROOT_TARGET:
                yield f"{wired}, and the team has no privileged creature"
            else:
                hint = _hint(target, names)
                yield f"{wired}, and no creature of the team has that name{hint}"


def note_gaps(
    config: TerrariumConfig,
    graph: GraphTopology,
    creatures: Mapping[str, Creature],
    added: list[Creature],
    resolver: Any,
) -> None:
    """Give the one who leads the ``added`` creatures what the recipe says in vain."""
    if not added:
        return
    team = [creatures[cid] for cid in graph.creature_ids if cid in creatures]
    gaps = [
        f"{config.place}: {gap}" if config.place else gap
        for gap in (
            *_channel_gaps(config, graph.channels),
            *_creator_gaps(config),
            *_wire_gaps(added, team, resolver),
        )
    ]
    for gap in gaps:
        logger.warning(gap)
    lead = next((one for one in added if one.is_privileged), added[0])
    lead.recipe_notes = [*config.notes, *gaps]


__all__ = ["note_gaps"]
