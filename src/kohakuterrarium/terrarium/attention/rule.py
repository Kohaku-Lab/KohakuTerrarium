"""The rule by which one creature reads one channel, and what follows from it."""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.agent.turn.later import AT_ONCE, WITH_ANOTHER, Pace
from kohakuterrarium.core.config.attention import (
    EVERYONE,
    NAMED,
    AttentionRule,
    said_of,
)
from kohakuterrarium.terrarium.attention.settings import load_settings
from kohakuterrarium.terrarium.creature.naming import record_key

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium

# In ``ChannelMessage.attention``, instead of a list of ids.
ALL = "*"


def general_rule(engine: "Terrarium") -> AttentionRule:
    """What holds where nothing else is said."""
    told = getattr(engine, "settings_of_host", None)
    return load_settings() if told is None else told.attention


def rule_of(engine: "Terrarium", creature: Any, channel: str) -> AttentionRule:
    """How ``creature`` reads ``channel``.

    What the channel says of this member goes before its own config, that before the
    channel, and that before the settings of KT.
    """
    graph = engine._topology.graphs.get(creature.graph_id)
    info = graph.channels.get(channel) if graph is not None else None
    block = info.attention if info is not None else None
    own = getattr(getattr(creature.agent, "config", None), "attention", None) or {}
    called = (channel, *reversed(info.former)) if info is not None else (channel,)
    itself = next((own[name] for name in called if name in own), None)
    names = (
        creature.creature_id,
        *creature.former_ids,
        creature.name,
        record_key(creature),
        *creature.former_names,
    )
    rule = general_rule(engine).with_block(block).with_block(itself)
    return rule.with_block(said_of(block, names))


def pace_of(rule: AttentionRule) -> Pace:
    """When what waits under ``rule`` is read."""
    if rule.mode == EVERYONE:
        return AT_ONCE
    if rule.mode == NAMED:
        return WITH_ANOTHER
    return Pace(rule.quiet_seconds, rule.messages, rule.pause_seconds)


def _is_among(creature: Any, who: Any) -> bool:
    if who == ALL:
        return True
    return not {creature.creature_id, *creature.former_ids}.isdisjoint(who or ())


def reads_at_once(engine: "Terrarium", creature: Any, channel: str, msg: Any) -> bool:
    """Whether ``creature`` reads ``msg``, which came in ``channel``, at once."""
    said = getattr(msg, "attention", None)
    if not said or _is_among(creature, said.get("named")):
        return True
    mode = rule_of(engine, creature, channel).mode
    if mode in (EVERYONE, NAMED):
        return mode == EVERYONE
    return _is_among(creature, said.get("now"))


__all__ = ["ALL", "general_rule", "pace_of", "reads_at_once", "rule_of"]
