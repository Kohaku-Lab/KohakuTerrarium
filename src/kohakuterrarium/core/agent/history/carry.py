"""Repeat on a new branch of a turn what came before the answer it replaces."""

from collections.abc import Collection, Iterable
from typing import Any

from kohakuterrarium.builtins.kt_ui.inline_state import INLINE_UI_STATE, block_ids
from kohakuterrarium.core.agent.turn.inbound import JOINED_EVENTS
from kohakuterrarium.core.slips.model import SLIP_EVENT
from kohakuterrarium.llm.cost import COST_FIELDS
from kohakuterrarium.llm.message import content_display_text
from kohakuterrarium.session.history.told import JOB_TOLD
from kohakuterrarium.session.store.events.carried import (
    CARRIED,
    INHERITED,
    is_repeated,
)
from kohakuterrarium.session.store.events.digest import job_of

_JOB_EVENTS = frozenset(
    {"tool_call", "tool_result", "subagent_call", "subagent_result"}
)
# What the model has of jobs stands before the messages that joined with them.
_RESULT_EVENTS = _JOB_EVENTS | {JOB_TOLD}
# What an answer consists of and what a page shows beside it.
_ANSWER_EVENTS = _JOB_EVENTS | {
    "processing_start",
    "processing_end",
    "processing_error",
    "assistant_round_start",
    "assistant_message",
    "assistant_image",
    "assistant_reasoning",
    "assistant_tool_calls",
    "text",
    "text_chunk",
    "subagent_tool",
    "background_result",
    JOB_TOLD,
    "activity:background_result",
    "activity:drive_turn",
    "activity:wire_inbound",
    "activity:page_message",
    "trigger_fired",
    "pearl_version",
    "widget",
    "widget_update",
}
# What became of a widget that is shown already.
_WIDGET_EVENTS = frozenset({"widget_state", "widget_message", "widget_close"})
# The place of an event in the log, and the tokens its job used once.
_OWN_FIELDS = frozenset(
    {
        "event_id",
        "ts",
        "turn_index",
        "spawned_in_turn",
        "branch_id",
        "parent_branch_path",
        "total_tokens",
        "prompt_tokens",
        "completion_tokens",
        "cached_tokens",
        INHERITED,
        *COST_FIELDS,
    }
)


def last_answer_start(turn: Iterable[dict[str, Any]]) -> int | None:
    """The first event id of the last answer in the rows of one branch of a turn.

    An answer begins with the run it was given in, or behind the question and
    what the branch repeats. None when the rows hold neither.
    """
    start = None
    begun = False
    for event in turn:
        kind, carried = event.get("type"), is_repeated(event)
        if kind == "processing_start" and not carried:
            start, begun = event["event_id"], True
        elif not begun and (carried or kind == "user_message"):
            start = event["event_id"] + 1
    return start


def _kept_rows(
    rows: list[dict[str, Any]], jobs: Collection[str], slips: Collection[str]
) -> list[dict[str, Any]]:
    """The rows of one branch that a new one repeats, in the order it holds them."""
    start = last_answer_start(rows) or 0
    before = [event for event in rows if event["event_id"] < start]
    answered = [event for event in before if event["type"] in _ANSWER_EVENTS]
    known = {job_of(event) for event in answered if event["type"] in _JOB_EVENTS}
    widgets = {event.get("widget_id") for event in answered if "widget_id" in event}

    def is_kept(event: dict[str, Any]) -> bool:
        kind = event["type"]
        if kind == SLIP_EVENT:
            return event.get("back") is not None or event.get("slip_id") in slips
        if kind in _WIDGET_EVENTS:
            return event.get("widget_id") in widgets
        if kind in _JOB_EVENTS and event["event_id"] >= start:
            return job_of(event) in jobs or job_of(event) in known
        if kind == JOB_TOLD and event["event_id"] >= start:
            return event["role"] == "user" and any(j in jobs for j in event["jobs"])
        return kind in JOINED_EVENTS or (
            kind in _ANSWER_EVENTS and event["event_id"] < start
        )

    after = [event for event in rows if event["event_id"] >= start]
    after.sort(key=lambda event: event["type"] not in _RESULT_EVENTS)
    return [event for event in (*before, *after) if is_kept(event)]


def _inline_states(
    events: list[dict[str, Any]], kept: list[dict[str, Any]], pair: tuple[int, int]
) -> list[dict[str, Any]]:
    """The newest state of every inline ``<ui>`` block in the answers of ``kept``."""
    newest = {
        event.get("block"): event
        for event in events
        if event.get("type") == INLINE_UI_STATE
        and (event.get("ui_turn"), event.get("ui_branch")) == pair
    }
    if not newest:
        return []
    blocks = {
        block
        for event in kept
        if event["type"] == "assistant_message"
        for block, _ in block_ids(
            content_display_text((event.get("message") or {}).get("content"))
        )
    }
    return [event for block, event in newest.items() if block in blocks]


def carry_turn(
    store: Any,
    agent_name: str,
    turn_index: int,
    branches: tuple[int, int],
    parent_branch_path: list[tuple[int, int]],
    *,
    jobs: Collection[str] = (),
    slips: Collection[str] = (),
) -> None:
    """Repeat a turn up to its last answer on the branch that answers it again.

    ``branches`` are the branch that holds the turn and the new one. The new one
    gets the earlier answers with their tools, and the messages that joined.
    Of the last answer it keeps the calls and results of ``jobs`` and of tools
    that began earlier. ``slips`` are the ids of the slips the kept messages hold.
    """
    source, target = branches
    events = store.get_events(agent_name)
    rows = [
        event
        for event in events
        if (event.get("turn_index"), event.get("branch_id")) == (turn_index, source)
    ]
    copies: dict[int, int] = {}
    place = {
        "turn_index": turn_index,
        "spawned_in_turn": turn_index,
        "branch_id": target,
        "parent_branch_path": [list(pair) for pair in parent_branch_path],
        CARRIED: True,
    }

    def translate(event: dict[str, Any]) -> dict[str, Any]:
        row = {k: v for k, v in event.items() if k not in _OWN_FIELDS} | place
        if "round_start_event_id" in row:
            row["round_start_event_id"] = copies.get(row["round_start_event_id"])
        if row["type"] == INLINE_UI_STATE:
            row["ui_branch"] = target
        return row

    def placed(event: dict[str, Any], event_id: int) -> None:
        copies[event["event_id"]] = event_id

    kept = _kept_rows(rows, jobs, slips)
    kept += _inline_states(events, kept, (turn_index, source))
    if kept:
        store.append_events(agent_name, kept, translate=translate, placed=placed)
