"""What the model was told of its jobs, for a log that is all there is of a conversation.

A ``job_told`` event is one message that hands the model a result, or the word that a job
runs in the background. ``jobs`` are those whose end it tells and ``running`` those that go
on. The answer to a call has none when the ``tool_result`` or ``subagent_result`` event
says the same words.
"""

from collections.abc import Collection, Iterable
from typing import Any

from kohakuterrarium.core.conversation.locator import TOOL_FEEDBACK_KIND
from kohakuterrarium.core.conversation.slips import SLIPS_KEY
from kohakuterrarium.core.jobs.ending import ending_of, put_before
from kohakuterrarium.llm.message import Message, content_parts_to_dicts
from kohakuterrarium.session.store.events.digest import job_of

JOB_TOLD = "job_told"


def told_row(
    message: Message,
    *,
    jobs: Iterable[str] = (),
    running: Iterable[str] = (),
    ahead: bool = False,
) -> dict[str, Any]:
    """The event of ``message``; ``ahead`` says it stands before what opened its turn."""
    content = message.content
    metadata = {k: v for k, v in message.metadata.items() if k != SLIPS_KEY}
    row = {
        "role": message.role,
        "content": (
            content_parts_to_dicts(content) if isinstance(content, list) else content
        ),
        "metadata": metadata,
        "jobs": list(jobs),
        "running": list(running),
    }
    if message.role == "tool":
        row |= {"tool_call_id": message.tool_call_id, "name": message.name}
    return row | ({"ahead": True} if ahead else {})


def told_message(event: dict[str, Any], include_metadata: bool) -> dict[str, Any]:
    """The message that a ``job_told`` event holds."""
    keys = ("role", "content", "tool_call_id", "name")
    message = {key: event[key] for key in keys if key in event}
    if include_metadata:
        metadata = message["metadata"] = dict(event.get("metadata") or {})
        for key in ("turn_index", "branch_id"):
            if key in metadata:
                metadata[key] = event.get(key)
    return message


def ended_jobs(events: Iterable[dict[str, Any]]) -> set[str]:
    """The jobs whose end ``events`` hold as the model was told it."""
    rows = (event for event in events if event.get("type") == JOB_TOLD)
    return {job for row in rows for job in row["jobs"]}


def running_words(events: Iterable[dict[str, Any]]) -> list[tuple[str, Any]]:
    """Call id and text of each result that only says that its job runs."""
    return [
        (event["tool_call_id"], event["content"])
        for event in events
        if event.get("type") == JOB_TOLD
        and event["role"] == "tool"
        and event["running"]
    ]


def told_once(
    events: list[dict[str, Any]], eligible_ids: Collection[int]
) -> list[dict[str, Any]]:
    """``events`` with each result either as it was told or as its tool returned it.

    A result that came back and was never told stands in the place of the word that
    its job runs, or, for a call in the text of an answer, is a message of its own.
    """

    def counts(event: dict[str, Any]) -> bool:
        event_id = event.get("event_id")
        return not isinstance(event_id, int) or event_id in eligible_ids

    rows = [e for e in events if e.get("type") == JOB_TOLD and counts(e)]
    if not rows:
        return events
    ended = ended_jobs(rows)
    returned = {
        job_of(e): e for e in events if e.get("type") == "tool_result" and counts(e)
    }
    untold = returned.keys() - ended
    told = {job for row in rows for job in (*row["jobs"], *row["running"])}
    # Calls written in the text of an answer have no message of their own.
    answered = {
        job
        for row in rows
        if row["role"] == "tool"
        for job in (*row["jobs"], *row["running"])
    }
    in_text = {
        str(event.get("tool_call_id") or job_of(event))
        for event in events
        if event.get("type") == "tool_call" and job_of(event) in told - answered
    }
    promised = {
        job
        for row in rows
        if row["role"] == "tool"
        for job in untold.intersection(row["running"])
    }
    apart = {job for row in rows for job in untold.intersection(row["running"])}
    apart -= promised
    kept = []
    for event in events:
        kind = event.get("type")
        if kind == "tool_result" and job_of(event) in apart:
            kept.append(_message_of(event))
            continue
        if kind == "tool_result" and (
            job_of(event) in ended or job_of(event) in promised
        ):
            continue
        if (
            kind == JOB_TOLD
            and event["role"] == "tool"
            and (late := promised.intersection(event["running"]))
        ):
            kept += [
                _in_place_of(event, returned[job])
                for job in event["running"]
                if job in late
            ]
            continue
        if kind == "assistant_tool_calls" and event.get("_synthetic_announce"):
            calls = [c for c in event["tool_calls"] if c["id"] not in in_text]
            if not calls:
                continue
            event = {**event, "tool_calls": calls}
        kept.append(event)
    return kept


def _in_place_of(word: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """``result`` where ``word`` said that its job runs."""
    place = {key: word.get(key) for key in ("event_id", "turn_index", "branch_id")}
    source = result.get("_source_event_id", result.get("event_id"))
    return {**result, **place, "_source_event_id": source}


def _message_of(result: dict[str, Any]) -> dict[str, Any]:
    """``result`` as the message that tells it apart from its call."""
    job = job_of(result)
    ending = ending_of(job, result)
    metadata = {
        "origin_known": False,
        "kind": TOOL_FEEDBACK_KIND,
        "job_ids": [job],
        "tool_result_phase": "final",
    }
    return {
        **result,
        "type": JOB_TOLD,
        "role": "user",
        "content": put_before(ending.delivery_line(), ending.told()),
        "metadata": metadata,
        "jobs": [job],
        "running": [],
    }


def place_ahead(messages: list[dict[str, Any]], begun: int) -> int:
    """Where the messages begin that opened the turn; none is before ``begun``."""
    at = len(messages)
    while at > begun and messages[at - 1]["role"] == "user":
        at -= 1
    return at


def in_call_order(messages: list[dict[str, Any]], running: Collection[int]) -> None:
    """Order the results behind each answer as its calls.

    The words that a job runs, named by their ``id()`` in ``running``, come first.
    """
    for at, message in enumerate(messages):
        calls = message.get("tool_calls") or ()
        if len(calls) < 2:
            continue
        place = {call.get("id"): number for number, call in enumerate(calls)}
        end = at + 1
        while end < len(messages) and messages[end]["role"] == "tool":
            end += 1
        messages[at + 1 : end] = sorted(
            messages[at + 1 : end],
            key=lambda one: (
                -1
                if id(one) in running
                else place.get(one.get("tool_call_id"), len(calls))
            ),
        )


__all__ = [
    "JOB_TOLD",
    "ended_jobs",
    "in_call_order",
    "place_ahead",
    "running_words",
    "told_message",
    "told_once",
    "told_row",
]
