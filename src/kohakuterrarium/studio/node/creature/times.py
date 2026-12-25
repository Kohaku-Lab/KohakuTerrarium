"""The times by which a creature wakes by itself, asked of the node it is on."""

from typing import Any

from kohakuterrarium.bootstrap.triggers import clock_triggers
from kohakuterrarium.core.config.serde import unpack_agent_config
from kohakuterrarium.modules.trigger import BaseTrigger, SchedulerTrigger
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.terrarium.creature.times import (
    drop_agent_time,
    set_agent_time,
    time_rows,
)
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def saved_times(store: Any, creature: str) -> list[dict[str, Any]]:
    """The times that ``creature`` of a saved session has when it runs again.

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
                    clock_triggers(unpack_agent_config(one["config_snapshot"]))
                )
    except (KeyError, TypeError, ValueError) as exc:
        logger.warning("times of a saved creature not read", error=str(exc))
    found = {name: one for name, one in found.items() if name not in dropped}
    for one in kept:
        if one.get("type") == SchedulerTrigger.__name__:
            trigger = SchedulerTrigger.from_resume_dict(one.get("data") or {})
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


@node_op("creatures.drop_time")
async def drop_time(service: Any, *, creature_id: str, name: str) -> dict[str, Any]:
    """Take one of its times from a creature; the row it had."""
    return await drop_agent_time(service.engine.get_creature(creature_id).agent, name)


__all__ = ["drop_time", "saved_times", "set_time"]
