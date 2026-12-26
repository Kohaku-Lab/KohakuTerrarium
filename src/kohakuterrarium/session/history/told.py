"""What the model was told of its jobs, for a log that is all there is of a conversation.

A ``job_told`` event is one message that hands the model a result, or the word that a job
runs in the background. ``jobs`` are those whose end it tells and ``running`` those that go
on. The answer to a call has none when the ``tool_result`` or ``subagent_result`` event
says the same words.
"""

from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from typing import Any

from kohakuterrarium.core.conversation.locator import TOOL_FEEDBACK_KIND
from kohakuterrarium.core.conversation.slips import SLIPS_KEY
from kohakuterrarium.core.jobs.ending import Ending, put_before
from kohakuterrarium.llm.message import Message, content_parts_to_dicts
from kohakuterrarium.session.store.events.digest import job_of

JOB_TOLD = "job_told"
# In the event of a result: the model reads of it in a message that comes later, whose
# ``job_told`` event names the job.
OWED = "owed"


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
    its job runs.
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
    kept = []
    for event in events:
        kind = event.get("type")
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


def place_ahead(messages: list[dict[str, Any]], begun: int) -> int:
    """Where the messages begin that opened the turn; none is before ``begun``."""
    at = len(messages)
    while at > begun and messages[at - 1]["role"] == "user":
        at -= 1
    return at


def tell_uncalled(messages: list[dict[str, Any]], endings: dict[int, Ending]) -> None:
    """Tell each result whose call no answer holds as one that comes by itself.

    Calls written in the text of an answer have such results. They stand behind the
    results that answer a call. ``endings`` are by the ``id()`` of the messages.
    """
    called = {
        call.get("id")
        for message in messages
        for call in message.get("tool_calls") or ()
    }
    kept: list[dict[str, Any]] = []
    waiting: list[dict[str, Any]] = []
    for message in messages:
        ending = endings.get(id(message))
        if ending is None or message["tool_call_id"] in called:
            if message["role"] != "tool":
                kept += waiting
                waiting = []
            kept.append(message)
            continue
        content = put_before(ending.delivery_line(), ending.told())
        told = {"role": "user", "content": content}
        if "metadata" in message:
            told["metadata"] = {
                **message["metadata"],
                "origin_known": False,
                "delivered": True,
                "kind": TOOL_FEEDBACK_KIND,
                "job_ids": [ending.job_id],
            }
        waiting.append(told)
    messages[:] = kept + waiting


def beside_their_calls(
    messages: list[dict[str, Any]],
    calls: Mapping[str, list[str]],
    endings: Mapping[int, Ending],
) -> None:
    """Put each result that stands elsewhere behind the answer that made its call.

    Something was said between the two. ``calls`` has the jobs of each call id in the
    order they began, ``endings`` are by the ``id()`` of the messages.
    """
    # By call id and number: the answers without a result for that call behind them.
    waiting: dict[tuple[str, int], int] = {}
    made: Counter[str] = Counter()
    strays: list[dict[str, Any]] = []
    unanswered: list[tuple[str, int]] = []
    for message in messages:
        if message["role"] != "tool":
            unanswered = []
            for call in message.get("tool_calls") or ():
                call_id = call.get("id") or ""
                unanswered.append((call_id, made[call_id]))
                made[call_id] += 1
            waiting |= dict.fromkeys(unanswered, id(message))
            continue
        call_id = message.get("tool_call_id") or ""
        answered = next((one for one in unanswered if one[0] == call_id), None)
        if answered is not None:
            unanswered.remove(answered)
            del waiting[answered]
        elif id(message) in endings:
            strays.append(message)
    moved: dict[int, list[dict[str, Any]]] = {}
    gone: set[int] = set()
    for message in strays:
        call_id, job = message["tool_call_id"], endings[id(message)].job_id
        jobs = calls.get(call_id, [])
        # With calls that were cleared away since, the numbers would name others.
        if job not in jobs or len(jobs) != made[call_id]:
            continue
        holder = waiting.pop((call_id, jobs.index(job)), None)
        if holder is not None:
            moved.setdefault(holder, []).append(message)
            gone.add(id(message))
    if moved:
        kept = [one for one in messages if id(one) not in gone]
        messages[:] = [m for one in kept for m in (one, *moved.get(id(one), ()))]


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
    "OWED",
    "beside_their_calls",
    "ended_jobs",
    "in_call_order",
    "place_ahead",
    "running_words",
    "tell_uncalled",
    "told_message",
    "told_once",
    "told_row",
]
