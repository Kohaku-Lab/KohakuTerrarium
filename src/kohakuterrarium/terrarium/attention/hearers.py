"""Who listens to a channel, on this machine and on others, and who is active in it."""

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.config.attention import ADDRESSED, NAMED
from kohakuterrarium.terrarium.attention.rule import pace_of, rule_of
from kohakuterrarium.terrarium.creature.naming import record_key

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium


@dataclass(frozen=True)
class Listener:
    """``names`` are what it was called before. ``active``: it wrote in the channel within
    its last turns. ``follows``: it listens to every channel to follow the team. ``mode``:
    how it reads the channel, ``named`` too for one that does not follow the talk."""

    id: str
    name: str
    names: tuple[str, ...] = ()
    active: bool = False
    follows: bool = False
    mode: str = ADDRESSED

    @property
    def is_unknown(self) -> bool:
        """Whether it stands for a machine that did not say yet who listens there."""
        return not self.name

    def to_dict(self) -> dict[str, Any]:
        return asdict(self) | {"names": list(self.names)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Listener":
        return cls(
            str(data["id"]),
            str(data.get("name") or data["id"]),
            tuple(map(str, data.get("names") or ())),
            bool(data.get("active")),
            bool(data.get("follows")),
            str(data.get("mode") or ADDRESSED),
        )


def _follows_team(creature: Any) -> bool:
    """A recipe that KT wrote of a session has no ``root:``, but a member of that name."""
    is_root = creature.is_privileged and record_key(creature) == "root"
    return is_root or getattr(creature, "follows_team", False)


def listeners_here(
    engine: "Terrarium", graph_ids: Iterable[str], channel: str
) -> list[Listener]:
    """The running creatures of these graphs of ``engine`` that listen to a channel."""
    found = []
    for graph_id in graph_ids:
        graph = engine._topology.graphs.get(graph_id)
        for cid, heard in graph.listen_edges.items() if graph is not None else ():
            creature = engine._creatures.get(cid)
            if channel not in heard or creature is None or not creature.is_running:
                continue
            desk = getattr(creature.agent, "reads_later", None)
            rule = rule_of(engine, creature, channel)
            before = {record_key(creature), *creature.former_names} - {creature.name}
            found.append(
                Listener(
                    cid,
                    creature.name,
                    (*creature.former_ids, *sorted(before)),
                    desk is not None and desk.is_active(channel, rule.active_turns),
                    _follows_team(creature),
                    NAMED if pace_of(rule).never else rule.mode,
                )
            )
    return found


def listeners_of(engine: "Terrarium", graph_id: str, channel: str) -> list[Listener]:
    """Everybody who hears what is said in a channel of a graph, on all machines."""
    link = getattr(engine, "_broadcast_adapter", None)
    graphs = [graph_id, *(link.beside(graph_id, channel) if link is not None else ())]
    found = {one.id: one for one in listeners_here(engine, graphs, channel)}
    for one in link.listeners_elsewhere(graph_id, channel) if link is not None else ():
        found.setdefault(one.id, one)
    return list(found.values())


async def tell_listeners(engine: "Terrarium") -> None:
    """After a change of who listens: whoever speaks from now on, on any machine, marks a
    message by who listens now."""
    link = getattr(engine, "_broadcast_adapter", None)
    if link is not None:
        await link.tell_listeners()


__all__ = ["Listener", "listeners_here", "listeners_of", "tell_listeners"]
