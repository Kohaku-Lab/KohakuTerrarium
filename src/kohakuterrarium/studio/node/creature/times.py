"""What wakes a creature without a word of its user, asked of the node it is on."""

from typing import Any

from kohakuterrarium.bootstrap.triggers import known_triggers
from kohakuterrarium.core.config.serde import unpack_agent_config
from kohakuterrarium.modules.trigger import (
    BaseTrigger,
    HappeningTrigger,
    SchedulerTrigger,
)
from kohakuterrarium.modules.trigger.times import (
    drop_agent_time,
    set_agent_time,
    time_rows,
)
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.happenings import Happening

logger = get_logger(__name__)

_SET_BY_A_USER = {kind.__name__: kind for kind in (SchedulerTrigger, HappeningTrigger)}


def saved_times(store: Any, creature: str) -> list[dict[str, Any]]:
    """What wakes ``creature`` of a saved session when it runs again: times, happenings.

    ``creature`` is the name its records are kept under (requires blocking).
    """
    kept = store.load_triggers(creature)
    dropped = {one["trigger_id"] for one in kept if one.get("dropped")}
    found: dict[str, BaseTrigger] = {}
    try:
        members = (store.meta.get(MANIFEST_KEY) or {}).get("creatures") or ()
        for one in members:
            if one.get("name") == creature and one.get("config_snapshot"):
                found.update(
                    known_triggers(unpack_agent_config(one["config_snapshot"]))
                )
    except (KeyError, TypeError, ValueError) as exc:
        logger.warning("times of a saved creature not read", error=str(exc))
    found = {name: one for name, one in found.items() if name not in dropped}
    for one in kept:
        if kind := _SET_BY_A_USER.get(one.get("type")):
            trigger = kind.from_resume_dict(one.get("data") or {})
            found.setdefault(one["trigger_id"], trigger)
    return time_rows(found.items())


@node_op("creatures.set_time")
async def set_time(
    service: Any, *, creature_id: str, when: dict[str, Any], prompt: str, name: str
) -> dict[str, Any]:
    """Wake a creature with ``prompt`` by the schedule ``when``; its row of the times.

    One that is called ``name`` already is replaced.
    """
    agent = service.engine.get_creature(creature_id).agent
    return await set_agent_time(agent, when, prompt, name)


@node_op("creatures.set_happening")
async def set_happening(
    service: Any, *, creature_id: str, when: dict[str, Any], prompt: str, name: str
) -> dict[str, Any]:
    """The same for a rule of :mod:`kohakuterrarium.utils.timing.happenings`."""
    agent = service.engine.get_creature(creature_id).agent
    return await set_agent_time(agent, when, prompt, name)


@node_op("creatures.drop_time")
async def drop_time(service: Any, *, creature_id: str, name: str) -> dict[str, Any]:
    """Take one of its times from a creature; the row it had."""
    return await drop_agent_time(service.engine.get_creature(creature_id).agent, name)


@node_op("creatures.happened")
async def happened(service: Any, *, happening: dict[str, Any]) -> list[dict[str, str]]:
    """Tell every creature that waits for it; ``{name, session}`` of those it wakes."""
    told, woken = Happening(**happening), []
    for creature in service.engine.list_creatures():
        manager = getattr(creature.agent, "trigger_manager", None)
        # In a session whose clock rests nothing wakes a creature by itself.
        rests = manager is None or manager.clock_rests
        sources = () if rests else manager.sources()
        waiting = [one for one in sources if isinstance(one, HappeningTrigger)]
        # Each of them hears it, for each has words of its own.
        if any([one.hear(told) for one in waiting]):
            woken.append({"name": creature.name, "session": creature.graph_id})
    return woken


__all__ = ["drop_time", "happened", "saved_times", "set_happening", "set_time"]
