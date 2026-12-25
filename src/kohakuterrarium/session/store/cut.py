"""What a fork takes of the tables beside the events when later events stay behind."""

import time
from collections.abc import Iterable, Iterator
from typing import Any

from kohakuterrarium.llm.cost import add_cost
from kohakuterrarium.session.store.records.channel_activity import ACTIVITY_KEY
from kohakuterrarium.session.store.records.limit_told import LIMIT_TOLD_KEY
from kohakuterrarium.session.store.team.latecomers import joins_with
from kohakuterrarium.session.store.protocol import SessionStoreLike
from kohakuterrarium.session.vault.io import (
    copy_rows,
    key_text,
    read_prefix,
    read_values,
    scan_keys,
)

USAGE_KEY = ":token_usage"
# What a creature had used before its session was forked, and until when; a limit does
# not count it.
USED_BEFORE_KEY = ":used_before"
# What the team below a creature cost, and whom its limit holds.
TEAM_MONEY_KEY = ":team_money"

# After these the next request starts with a small context again.
_EMPTIED = ("compact_complete", "context_cleared")
_TOTALS = {
    "total_input_tokens": "prompt_tokens",
    "total_output_tokens": "completion_tokens",
    "total_cached_tokens": "cached_tokens",
}


def agent_of(event_key: str) -> str:
    """The namespace that an event is recorded under."""
    return event_key.rpartition(":e")[0]


def moment_of(events: Iterable[tuple[str, dict[str, Any]]], at_event_id: int) -> float:
    """When a cut behind this event is: at the end of a turn, or in the middle of one.

    What is noted of a turn after its end does not make it longer. A place without an
    event of its own is where the last one before it was.
    """
    before = [one for one in events if one[1]["event_id"] <= at_event_id]
    if not before:
        return 0.0
    key, point = max(before, key=lambda one: one[1]["event_id"])
    ends = [
        event.get("ts") or 0.0
        for other, event in before
        if event.get("type") == "processing_end"
        and agent_of(other) == agent_of(key)
        and event.get("turn_index") == point.get("turn_index")
        and event.get("branch_id") == point.get("branch_id")
    ]
    return float(max(ends, default=point.get("ts") or 0.0))


class Cut:
    """Where a fork ends: ``taken`` are its events, as ``(key, event)`` in their order."""

    def __init__(
        self, source: SessionStoreLike, taken: Iterable[tuple[str, dict[str, Any]]]
    ) -> None:
        self._source = source
        self._taken: dict[str, list[dict[str, Any]]] = {}
        keys = set()
        for key, event in taken:
            keys.add(key)
            self._taken.setdefault(agent_of(key), []).append(event)
        # The first event of each agent that stays behind, and all of them.
        self._behind: dict[str, str] = {}
        self._left: dict[str, list[str]] = {}
        for key in map(key_text, scan_keys(source.events)):
            if key not in keys:
                self._behind.setdefault(agent_of(key), key)
                self._left.setdefault(agent_of(key), []).append(key)

    @property
    def wrote(self) -> set[str]:
        """Who wrote events that are in the fork."""
        return set(self._taken)

    @property
    def behind(self) -> set[str]:
        """Who wrote events that are not in the fork."""
        return set(self._behind)

    def latecomers(self) -> set[str]:
        """The creatures that joined the session after the cut."""
        firsts = {
            key: agent
            for agent, key in self._behind.items()
            if agent not in self._taken
        }
        rows = read_values(self._source.events, list(firsts), what="first event")
        return {firsts[key_text(key)] for key, event in rows if joins_with(event)}

    def left_behind(self, agent: str) -> Iterator[dict[str, Any]]:
        """The events of ``agent`` from after the cut."""
        keys = self._left.get(agent, [])
        for _, event in read_values(self._source.events, keys, what="event behind"):
            if isinstance(event, dict):
                yield event

    def copy_turn_rollups(self, dest: SessionStoreLike) -> None:
        """Copy the figures of the turns that the fork has."""
        last = {
            agent: max((event.get("turn_index") or 0 for event in events), default=0)
            for agent, events in self._taken.items()
        }
        keys = []
        for key in map(key_text, scan_keys(self._source.turn_rollup)):
            agent, _, turn = key.rpartition(":turn:")
            if agent not in self._behind or int(turn) <= last.get(agent, 0):
                keys.append(key)
        copy_rows(self._source.turn_rollup, dest.turn_rollup, keys, what="turn rollup")

    def copy_channels(self, dest: SessionStoreLike) -> None:
        """Copy the channel messages from before the first event that stays behind."""
        keys = list(self._behind.values())
        first = read_values(self._source.events, keys, what="event behind the cut")
        times = [
            event["ts"]
            for _, event in first
            if isinstance(event, dict) and event.get("event_id") and event.get("ts")
        ]
        end = min(times, default=float("inf"))
        rows = read_prefix(self._source.channels, what="channel message")
        keys = [key_text(key) for key, row in rows if _time_of(row) < end]
        copy_rows(self._source.channels, dest.channels, keys, what="channel message")

    def say_usage(self, dest: SessionStoreLike) -> None:
        """Write what each agent had used, and how full its context was, at the cut."""
        for agent in self._behind:
            usage = _usage_of(self._taken.get(agent, ()))
            if usage is not None:
                dest.state[f"{agent}{USAGE_KEY}"] = usage

    def begin_count(self, dest: SessionStoreLike) -> None:
        """Note what each agent had used, so that its limit counts from here on."""
        usage = {
            key.removesuffix(USAGE_KEY): dest.state[key]
            for key in map(key_text, scan_keys(dest.state))
            if key.endswith(USAGE_KEY)
        }
        for agent in self.wrote | set(usage):
            used = usage.get(agent)
            before = dict(used) if isinstance(used, dict) else {}
            dest.state[f"{agent}{USED_BEFORE_KEY}"] = {**before, "until": time.time()}

    def keeps_state(self, key: str) -> bool:
        """Whether a row of the state is as it was at the cut."""
        if key.endswith((USED_BEFORE_KEY, TEAM_MONEY_KEY, LIMIT_TOLD_KEY)):
            return False
        return not any(
            key.endswith(of_then) and key.removesuffix(of_then) in self._behind
            for of_then in (USAGE_KEY, ACTIVITY_KEY)
        )


def _time_of(row: Any) -> float:
    return (row.get("ts") if isinstance(row, dict) else None) or 0.0


def _usage_of(events: Iterable[dict[str, Any]]) -> dict[str, Any] | None:
    usage: dict[str, Any] = {}
    for event in events:
        if event.get("type") in _EMPTIED and usage:
            usage["last_prompt_tokens"] = 0
        if event.get("type") != "token_usage":
            continue
        for total, part in _TOTALS.items():
            usage[total] = usage.get(total, 0) + int(event.get(part) or 0)
        usage["last_prompt_tokens"] = int(event.get("prompt_tokens") or 0)
        add_cost(usage, event)
    return usage or None


__all__ = ["Cut", "agent_of", "moment_of"]
