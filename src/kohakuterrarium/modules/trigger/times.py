"""What wakes a creature without a word of its user, times and happenings: read, set and
taken away on its agent."""

import math
from collections.abc import Iterable
from typing import Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.modules.trigger import (
    HappeningTrigger,
    SchedulerTrigger,
    TimerTrigger,
)
from kohakuterrarium.modules.trigger.when import is_happening
from kohakuterrarium.utils.timing.happenings import say


def time_of(trigger: Any) -> dict[str, Any] | None:
    """When ``trigger`` fires, as a config writes it; None for one that KT cannot tell of."""
    if isinstance(trigger, HappeningTrigger):
        return dict(trigger.rule)
    if isinstance(trigger, TimerTrigger):
        return {"interval": trigger.interval}
    if not isinstance(trigger, SchedulerTrigger):
        return None
    keys = ("daily_at", "hourly_at", "every_minutes", "days")
    given = {key: getattr(trigger, key) for key in keys}
    return {key: value for key, value in given.items() if value is not None}


def time_rows(triggers: Iterable[tuple[str, Any]]) -> list[dict[str, Any]]:
    """``{id, when, at, prompt}`` of the times and happenings of ``triggers``; the time
    ``at`` of the next one is None for a happening."""
    return [
        {
            "id": name,
            "when": _in_words(trigger),
            "at": trigger.next_at(),
            "prompt": trigger.prompt or "",
        }
        for name, trigger in triggers
        if time_of(trigger) is not None
    ]


def next_wakes(triggers: Iterable[tuple[str, Any]]) -> list[dict[str, Any]]:
    """``{id, at}`` of those of ``triggers`` that a clock makes due, and ``{id, at, when}``
    of the happenings, whose ``at`` is None; the first one first."""
    rows = []
    for name, trigger in triggers:
        rule = time_of(trigger)
        if rule is not None and is_happening(rule):
            rows.append({"id": name, "at": None, "when": rule})
        elif rule is not None and (at := trigger.next_at()) is not None:
            rows.append({"id": name, "at": at})
    return sorted(rows, key=lambda row: row["at"] or math.inf)


def agent_times(agent: Any) -> list[dict[str, Any]]:
    """``{id, when, at, prompt}`` of each time and happening that wakes ``agent``."""
    manager = getattr(agent, "trigger_manager", None)
    if manager is None:
        return []
    found = {
        one.trigger_id: manager.get_trigger(one.trigger_id) for one in manager.list()
    }
    # No clock wakes a creature on trial.
    return [
        row | {"at": manager.next_at(found[row["id"]])}
        for row in time_rows(found.items())
    ]


async def set_agent_time(
    agent: Any, when: dict[str, Any], prompt: str, name: str = ""
) -> dict[str, Any]:
    """Wake ``agent`` with ``prompt`` by the schedule or happening ``when``; its row.

    One that is called ``name`` already is replaced. While a turn runs its times are
    left out, except those of a time of day: the next one would be a day later.
    """
    if getattr(agent, "trigger_manager", None) is None:
        raise InvalidRequestError("This creature is run from outside and has no times")
    if is_happening(when):
        trigger = HappeningTrigger(prompt=prompt, **when)
    else:
        busy = not when.get("daily_at")
        trigger = SchedulerTrigger(prompt=prompt, skip_busy=busy, **when)
    if name:
        await agent.remove_trigger(name)
    made = await agent.add_trigger(trigger, name or None)
    return next(row for row in agent_times(agent) if row["id"] == made)


async def drop_agent_time(agent: Any, name: str) -> dict[str, Any]:
    """Take one of its times from ``agent``; the row it had."""
    there = agent_times(agent)
    row = next((one for one in there if one["id"] == name), None)
    if row is None:
        known = ", ".join(one["id"] for one in there) or "none"
        raise NotFoundError(f"There is no time {name!r}; there are: {known}")
    await agent.remove_trigger(name)
    return row


def _in_words(trigger: HappeningTrigger | SchedulerTrigger | TimerTrigger) -> str:
    if isinstance(trigger, HappeningTrigger):
        return say(trigger.rule)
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


__all__ = [
    "agent_times",
    "drop_agent_time",
    "next_wakes",
    "set_agent_time",
    "time_of",
    "time_rows",
]
