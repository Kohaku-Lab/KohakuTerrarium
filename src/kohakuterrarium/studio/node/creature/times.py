"""The times by which a creature wakes by itself: read, set and taken away."""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.bootstrap.triggers import clock_triggers
from kohakuterrarium.core.config.serde import unpack_agent_config
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.modules.trigger import (
    BaseTrigger,
    SchedulerTrigger,
    TimerTrigger,
)
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def times_of(agent: Any) -> list[dict[str, Any]]:
    """``{id, when, at, prompt}`` of each time that ``agent`` wakes by."""
    manager = getattr(agent, "trigger_manager", None)
    if manager is None:
        return []
    found = {
        one.trigger_id: manager.get_trigger(one.trigger_id) for one in manager.list()
    }
    rows = _rows(found.items())
    # No clock wakes a creature on trial.
    return [row | {"at": manager.next_at(found[row["id"]])} for row in rows]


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
    return _rows(found.items())


def _rows(triggers: Iterable[tuple[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "id": name,
            "when": _in_words(trigger),
            "at": trigger.next_at(),
            "prompt": trigger.prompt or "",
        }
        for name, trigger in triggers
        if isinstance(trigger, (SchedulerTrigger, TimerTrigger))
    ]


def _in_words(trigger: SchedulerTrigger | TimerTrigger) -> str:
    if isinstance(trigger, TimerTrigger):
        return f"every {trigger.interval:g} seconds"
    if trigger.daily_at:
        when = f"daily at {trigger.daily_at}"
    elif trigger.hourly_at is not None:
        when = f"hourly at minute {trigger.hourly_at}"
    else:
        when = f"every {trigger.every_minutes} minutes"
    days = ", ".join(map(str, trigger.days or ()))
    return f"{when} on {days}" if days else when


@node_op("creatures.set_time")
async def set_time(
    service: Any, *, creature_id: str, when: dict[str, Any], prompt: str, name: str
) -> dict[str, Any]:
    """Wake a creature with ``prompt`` by the schedule ``when``; its row of the times.

    One that is called ``name`` already is replaced.
    """
    agent = service.engine.get_creature(creature_id).agent
    if getattr(agent, "trigger_manager", None) is None:
        raise InvalidRequestError("This creature is run from outside and has no times")
    trigger = SchedulerTrigger(prompt=prompt, **when)
    if name:
        await agent.remove_trigger(name)
    made = await agent.add_trigger(trigger, name or None)
    return next(row for row in times_of(agent) if row["id"] == made)


@node_op("creatures.drop_time")
async def drop_time(service: Any, *, creature_id: str, name: str) -> dict[str, Any]:
    """Take one of its times from a creature; the row it had."""
    agent = service.engine.get_creature(creature_id).agent
    there = times_of(agent)
    row = next((one for one in there if one["id"] == name), None)
    if row is None:
        known = ", ".join(one["id"] for one in there) or "none"
        raise NotFoundError(f"There is no time {name!r}; there are: {known}")
    await agent.remove_trigger(name)
    return row


__all__ = ["drop_time", "saved_times", "set_time", "times_of"]
