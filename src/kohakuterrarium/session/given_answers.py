"""Answers of the user that a killed process took and gave to no turn.

A question is closed in the event log before its answer reaches the creature: as the
result of the call that waits for it, as a message, or, for a bare no, as a slip.
"""

from typing import Any

from kohakuterrarium.core.slips.saved import saved_rows
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.modules.output.questions.model import (
    ANSWER_PREFIX,
    SOURCE,
    answer_message,
    read_answer,
    split_version_id,
)
from kohakuterrarium.session.readonly.logged import begins_turn
from kohakuterrarium.session.store.events.carried import is_carried

_JOB_ENDS = frozenset({"tool_result", "background_result"})
# An answer waits in the queue behind what came before it. After so many turns it was read.
READ_WITHIN = 64


def left_answers(
    store: Any, agent: str, since: float
) -> tuple[list[dict[str, Any]], set[str]]:
    """The answers given at or after ``since`` that ``agent`` has not read, oldest first.

    Each is an input ``{id, content, ts, waited_for}``; ``waited_for`` tells whether
    the creature stood still for it. With them come the ids of the messages that
    were taken for an answer. Requires blocking.
    """
    given: list[dict[str, Any]] = []
    heard: set[str] = set()
    told: set[Any] = {row.get("key") for row in _of_ask(saved_rows(store, agent))}
    begun = 0
    for event in store.iter_events_reversed(agent, jobs=False):
        if float(event.get("ts") or 0) < since or begun == READ_WITHIN:
            break
        begun += begins_turn(event)
        if event.get("type") != "user_input":
            # That row is for the user; the model reads the one behind it.
            told |= {event.get("pending_id")}
        if event.get("type") == "slip":
            told |= {row.get("key") for row in _of_ask([event])}
        elif _is_answer(event):
            heard.add(event.get("input_id") or "")
            given.append(event)
    found = []
    for event in reversed(given):
        version = event["widget_id"]
        question_id = split_version_id(version)[0]
        if told & {f"{ANSWER_PREFIX}{version}", question_id}:
            continue
        asked = store.last_question_row(agent, version)
        spec = (asked or {}).get("spec") or {}
        job = spec.get("job_id") if spec.get("wait") else None
        if asked is None or (job and _has_ended(store, agent, job, since)):
            continue
        reply = UIReply(version, event.get("action_id") or "", event.get("values"))
        answer = read_answer(spec, reply.action_id, reply.values)
        found.append(
            {
                "id": f"{ANSWER_PREFIX}{version}",
                "content": answer_message(version, spec, answer, event.get("by") or ""),
                "ts": float(event.get("ts") or 0),
                "waited_for": bool(job),
            }
        )
    return found, heard - {""}


def _has_ended(store: Any, agent: str, job: str, since: float) -> bool:
    """Whether the call ``job`` was given a result at or after ``since``."""
    seqs = [seq for seq, ends, of in store.job_rows(agent) if ends and of == job]
    return any(
        event.get("type") in _JOB_ENDS and float(event.get("ts") or 0) >= since
        for event in store.get_events_at_seqs(agent, seqs).values()
    )


def _is_answer(event: dict[str, Any]) -> bool:
    replied = event.get("type") == "widget_close" and event.get("reason") == "replied"
    of_ask = replied and split_version_id(event.get("widget_id")) is not None
    return of_ask and not is_carried(event)


def _of_ask(slips: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [slip for slip in slips if slip.get("source") == SOURCE]


__all__ = ["left_answers"]
