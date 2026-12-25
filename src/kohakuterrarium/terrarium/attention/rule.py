"""The rule by which one creature reads one channel, and what follows from it."""

import math
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.agent.turn.later import AT_ONCE, WITH_ANOTHER, Pace
from kohakuterrarium.core.config.attention import (
    ADDRESSED,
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


def _of_its_life(creature: Any) -> dict[str, Any]:
    """The rule of a creature that wakes at times of its own, as a Gems does: the talk of
    others does not wake it, and while it rests only its name does."""
    is_resting = getattr(
        getattr(creature.agent, "reads_later", None), "is_resting", None
    )
    if is_resting is None:
        return {}
    mode = NAMED if is_resting() else ADDRESSED
    return {"mode": mode, "quiet_seconds": math.inf, "messages": math.inf}


def rule_of(engine: "Terrarium", creature: Any, channel: str) -> AttentionRule:
    """How ``creature`` reads ``channel``.

    What the channel says of this member goes before its own config, that before the way
    it lives, that before the channel, and that before the settings of KT.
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
    rule = general_rule(engine).with_block(block).with_block(_of_its_life(creature))
    return rule.with_block(itself).with_block(said_of(block, names))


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
    rule = rule_of(engine, creature, channel)
    if rule.mode in (EVERYONE, NAMED):
        return rule.mode == EVERYONE
    now = said.get("now")
    # Who does not follow the talk is not meant by what is for nobody in particular.
    return _is_among(creature, now) and not (now == ALL and pace_of(rule).never)


__all__ = ["ALL", "general_rule", "pace_of", "reads_at_once", "rule_of"]
