"""Whether one creature asks before it changes something: as Settings says, or as the user
chose for it in its conversation.
"""

from typing import Any

import kohakuterrarium.builtins.plugins.permgate.asking as asking
import kohakuterrarium.builtins.plugins.permgate.own_word as own_word
from kohakuterrarium.builtins.plugins.permgate.remembered import context_of
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.manage.unattended import GATE, asks_first
from kohakuterrarium.terrarium.creature.modules import (
    agent_list_modules,
    agent_set_plugin_options,
    agent_toggle_plugin,
)
from kohakuterrarium.terrarium.service.node.registry import node_op

# What a user may choose for one creature.
AS_SET = "settings"
CHOICES = (asking.ASK, asking.FREE, AS_SET)
# Where it comes from that a creature asks or not.
HERE, SETTINGS, START = "here", "settings", "start"


def _told(creature: Any, settings: dict[str, Any]) -> dict[str, Any]:
    on = asks_first(creature)
    if on is None:
        return {"asks": None, "whose": "", "settings": settings["ask"]}
    source = context_of(creature.agent)
    asks = on and not asking.never_asks(source)
    as_set = settings["ask"] and not asking.everyone_is_free(source)
    if own_word.read(source)[0] == (asking.ASK if asks else asking.FREE):
        whose = HERE
    else:
        whose = SETTINGS if asks == as_set else START
    return {"asks": asks, "whose": whose, "settings": as_set}


@node_op("approvals.ended")
async def ended(service: Any, *, creature_id: str) -> dict[str, Any] | None:
    """The ``question`` on which the user said "never ask again" for this creature and
    others, and whose they are (``reach``); None when that is not what holds."""
    file = _file_of(service, creature_id)
    question = asking.ended_with(file)
    return {"question": question, "reach": asking.reach_in(file)} if question else None


@node_op("approvals.go_back")
async def go_back(service: Any, *, creature_id: str, question: str) -> bool:
    """Take back what was said on ``question``; False when something else holds since."""
    return asking.go_back(_file_of(service, creature_id), question)


def _file_of(service: Any, creature_id: str) -> Any:
    return asking.file_for(context_of(service.engine.get_creature(creature_id).agent))


@node_op("approvals.of_one")
async def of_one(
    service: Any, *, creature_id: str, settings: dict[str, Any]
) -> dict[str, Any]:
    """Whether a creature ``asks`` (None for one that cannot), ``whose`` choice that is,
    and what ``settings`` say; those are given as the host has them."""
    return _told(service.engine.get_creature(creature_id), settings)


@node_op("approvals.choose_for_one")
async def choose_for_one(
    service: Any, *, creature_id: str, choice: str, settings: dict[str, Any]
) -> dict[str, Any]:
    """Have one creature ask, go ahead, or do as Settings says; answers like ``of_one``."""
    if choice not in CHOICES:
        raise InvalidRequestError(f"Unknown answer: {choice}")
    creature = service.engine.get_creature(creature_id)
    agent, on = creature.agent, asks_first(creature)
    if on is None:
        raise InvalidRequestError(
            f"{creature.name} cannot ask before it changes things"
        )
    source = context_of(agent)
    configured = _configured(agent)
    match choice:
        case asking.ASK:
            wanted = True
        case asking.FREE:
            wanted = False
        case _:
            own_word.forget(source)
            follows = settings["ask"] or asking.everyone_is_free(source)
            wanted = follows if configured is None else configured
    if wanted and not on and configured is None and not agent.plugin_options.get(GATE):
        agent_set_plugin_options(agent, GATE, settings["options"])
    await agent_toggle_plugin(agent, GATE, wanted, by_hand=choice != AS_SET)
    if choice != AS_SET and own_word.read(source)[0] != choice:
        # a gate that was never on has no place of its own yet
        asking.say_for_one(source, choice)
    asking.let_through()
    return _told(creature, settings)


def _configured(agent: Any) -> bool | None:
    """Whether the creature's own config has the gate on; None when it does not say."""
    modules = agent_list_modules(agent)
    return next(
        (one["configured_enabled"] for one in modules if one["name"] == GATE), None
    )


__all__ = ["AS_SET", "CHOICES", "choose_for_one", "ended", "go_back", "of_one"]
