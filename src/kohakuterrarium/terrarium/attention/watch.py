"""Connecting an agent to the rule of its channels, and following changes of it."""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.agent.turn.later import AT_ONCE, Pace
from kohakuterrarium.core.events import WITH_NEXT
from kohakuterrarium.core.host_resources import engine_of
from kohakuterrarium.terrarium.attention.asked import is_asked
from kohakuterrarium.terrarium.attention.outside import OUTSIDE
from kohakuterrarium.terrarium.attention.rule import pace_of, reads_at_once, rule_of
from kohakuterrarium.terrarium.attention.stamp import also_read_by
from kohakuterrarium.terrarium.spawn.answer import is_expected

if TYPE_CHECKING:
    from kohakuterrarium.modules.trigger.channel import ChannelTrigger
    from kohakuterrarium.terrarium.engine.engine import Terrarium


def _creature_of(agent: Any) -> tuple[Any, Any]:
    """The engine of ``agent`` and its creature there, or two ``None``."""
    engine = engine_of(agent)
    if engine is None:
        return None, None
    found = engine._creatures.get(getattr(agent, "_creature_id", None) or "")
    return (engine, found) if found is not None else (None, None)


def follow_rule(agent: Any, trigger: "ChannelTrigger") -> None:
    """Have ``agent`` read what comes through ``trigger`` by the rule of the channel."""
    desk = getattr(agent, "reads_later", None)
    if desk is None:
        return

    def pace(channel: str) -> Pace:
        engine, creature = _creature_of(agent)
        return (
            AT_ONCE if engine is None else pace_of(rule_of(engine, creature, channel))
        )

    def is_for_later(message: Any) -> bool | str:
        engine, creature = _creature_of(agent)
        if engine is None:
            return False
        if reads_at_once(engine, creature, trigger.channel_name, message):
            return False
        return WITH_NEXT if OUTSIDE in (message.attention or {}) else True

    def others(message: Any) -> list[str]:
        engine, creature = _creature_of(agent)
        if engine is None:
            return []
        return also_read_by(engine, creature, trigger.channel_name, message)

    def hint(message: Any) -> str:
        _engine, creature = _creature_of(agent)
        ways = creature.own_ways if creature is not None else None
        if ways is None or not is_asked(message, creature.creature_id):
            return ""
        return f"[{ways.answers(f'#{trigger.channel_name}')}]"

    def is_awaited() -> bool:
        _engine, creature = _creature_of(agent)
        return creature is not None and agent.turn_over and is_expected(creature)

    desk.pace_of = pace
    desk.is_awaited = is_awaited
    trigger.reads_later = is_for_later
    trigger.read_with = others
    trigger.hint = hint


def look_again(engine: "Terrarium", graph_id: str | None = None) -> None:
    """Have the creatures, of one graph or all, look when to read what waits for them."""
    for creature in list(engine._creatures.values()):
        desk = getattr(creature.agent, "reads_later", None)
        if desk is not None and graph_id in (None, creature.graph_id):
            desk.look()
    link = getattr(engine, "_broadcast_adapter", None)
    if link is not None:
        link.listeners_changed()


__all__ = ["follow_rule", "look_again"]
