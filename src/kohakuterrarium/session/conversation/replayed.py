"""What the log alone tells of a conversation."""

import re
from collections.abc import Callable

from kohakuterrarium.session.history.replay import select_live_event_ids
from kohakuterrarium.session.history.subagent_calls import as_function_calls
from kohakuterrarium.session.store.events.digest import job_of


def replayed_compact_state(messages: list[dict]) -> dict:
    """Recover compact numbering from the selected representation, without cooldown."""
    rounds = [
        int(match.group(1))
        for message in messages
        if message.get("role") == "assistant"
        and isinstance(message.get("content"), str)
        and (
            match := re.match(
                r"\[Previous context summary \(compact round (\d+)\)\]",
                message["content"],
            )
        )
    ]
    return {"compact_count": max(rounds, default=0), "last_compact_time": 0.0}


def replay_context(
    events: list[dict],
    selected: dict[int, int],
    cutoff: int,
    before_turn: int | None,
    replay: Callable,
    parent_paths: dict[int, tuple[tuple[int, int], ...]] | None = None,
) -> list[dict]:
    """Replay the selected branches after ``cutoff``, with calls whose results came later."""
    events = as_function_calls(events)
    live_ids = select_live_event_ids(
        events, branch_view=selected, parent_paths=parent_paths
    )
    ancestor_jobs = {
        job_of(event)
        for event in events
        if event.get("type") == "tool_call"
        and event.get("event_id") in live_ids
        and (before_turn is None or event.get("turn_index", before_turn) < before_turn)
    }
    retained = [
        event
        for event in events
        if event.get("event_id", 0) > cutoff
        and (
            before_turn is None
            or event.get("turn_index", before_turn) < before_turn
            or event.get("type") == "tool_result"
            and job_of(event) in ancestor_jobs
        )
    ]
    jobs = {job_of(event) for event in retained if event.get("type") == "tool_result"}
    calls = [
        event
        for event in events
        if event.get("event_id", 0) <= cutoff
        and event.get("type") == "tool_call"
        and job_of(event) in jobs
    ]
    return replay(
        [*calls, *retained], branch_view=selected, include_metadata=True, resumable=True
    )


__all__ = ["replay_context", "replayed_compact_state"]
