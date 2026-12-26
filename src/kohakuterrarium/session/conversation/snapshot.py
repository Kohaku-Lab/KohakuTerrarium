"""Select compatible conversation checkpoints and reconstruct their live suffix."""

import re
from collections.abc import Collection
from copy import deepcopy
from typing import Any, Callable, NamedTuple

from kohakuterrarium.core.compact.branch import compact_source_path_from_event
from kohakuterrarium.core.conversation.locator import is_summary
from kohakuterrarium.core.conversation.settled_identity import delivered_jobs
from kohakuterrarium.core.conversation.slips import join_loose_slips
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.session.history.branch_paths import index_parent_paths
from kohakuterrarium.session.history.prefix_window import StandInNeededError
from kohakuterrarium.session.history.replay import (
    REWOUND_EVENT,
    compact_covered_event_ids,
    select_live_event_ids,
)
from kohakuterrarium.session.history.subagent_calls import as_function_calls
from kohakuterrarium.session.history.told import ended_jobs, running_words
from kohakuterrarium.session.store.events.digest import STUB_FLAG, job_of
from kohakuterrarium.session.store.records.conversation.snapshot import load_records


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


def _fresh(store: Any, namespace: str, events: list[dict], watermark: int) -> bool:
    latest = max((event.get("event_id", 0) for event in events), default=0)
    if watermark <= latest:
        return True
    # This namespace ends below the watermark, so another agent reached it
    # exactly when the store-wide maximum did.
    store_max = getattr(store, "global_max_event_id", None)
    if type(store_max) is int:
        return store_max >= watermark
    getter = getattr(store, "get_all_events", None)
    if not callable(getter):
        return False
    return any(
        not key.startswith(f"{namespace}:e") and event.get("event_id", 0) >= watermark
        for key, event in getter()
    )


def _continued_by(
    path: list, selected: dict[int, int], before_turn: int | None
) -> bool:
    """Whether the view extends the checkpoint path with only later turns."""
    if before_turn is not None or not path:
        return False
    recorded = {tuple(pair) for pair in path}
    chosen = set(selected.items())
    last = path[-1][0]
    return recorded < chosen and all(turn > last for turn, _ in chosen - recorded)


def _prefix(
    record: dict,
    selected: dict[int, int],
    before_turn: int | None,
    *,
    empty_boundary: bool = False,
) -> tuple[list[dict], int, bool] | None:
    pairs = {
        (turn, branch)
        for turn, branch in selected.items()
        if before_turn is None or turn < before_turn
    }
    exact = before_turn is None and dict(record["path"]) == selected
    # Later turns appended after the checkpoint keep its lineage intact.
    lineage = exact or _continued_by(record["path"], selected, before_turn)
    kept, last_turn = [], 0
    open_turn = None
    cut = False
    for message in record["messages"]:
        role, metadata = message["role"], message.get("metadata") or {}
        if role == "system":
            kept.append(message)
            continue
        if metadata.get("compact_summary") or (
            role == "assistant"
            and isinstance(message["content"], str)
            and message["content"].startswith(
                "[Previous context summary (compact round "
            )
        ):
            inputs = compact_source_path_from_event(metadata)
            if (
                inputs is None
                and not lineage
                or inputs is not None
                and not inputs.issubset(pairs)
            ):
                return None
            if inputs:
                last_turn = max(last_turn, max(turn for turn, _ in inputs))
            kept.append(message)
            continue
        if role == "user" and metadata.get("kind") != "tool_results":
            turn, branch = metadata.get("turn_index"), metadata.get("branch_id")
            if (
                type(turn) is not int
                or type(branch) is not int
                or turn <= 0
                or branch <= 0
            ):
                if not lineage:
                    return None
            elif (turn, branch) not in pairs:
                cut = True
                break
            else:
                open_turn = (turn, branch)
                last_turn = max(last_turn, turn)
        elif not lineage and open_turn is None:
            return None
        kept.append(message)
    if (
        not empty_boundary
        and not any(message["role"] != "system" for message in kept)
        and (
            not exact
            or any(message["role"] != "system" for message in record["messages"])
        )
    ):
        return None
    return (
        deepcopy(kept),
        record["path"][-1][0] if lineage and not cut else last_turn,
        lineage and not cut,
    )


def _turn_openers(events: list[dict]) -> list[dict]:
    """Every user message, plus the first event of each branch without one."""
    seen = {
        (event.get("turn_index"), event.get("branch_id"))
        for event in events
        if event.get("type") == "user_message"
    }
    openers = []
    for event in events:
        pair = (event.get("turn_index"), event.get("branch_id"))
        if event.get("type") == "user_message" or pair not in seen:
            openers.append(event)
        seen.add(pair)
    return openers


def _boundary_turn(
    record: dict, openers: list[dict], selected: dict[int, int], before_turn: int | None
) -> int | None:
    """The last turn a context clear covers, when the view continues past it."""
    cutoff = record.get("context_cutoff_event_id", 0)
    path = dict(record["path"])
    covered = [
        event
        for event in openers
        if event.get("event_id", 0) <= cutoff
        and event.get("turn_index") in path
        and path[event["turn_index"]] == event.get("branch_id")
    ]
    prior = [e for e in covered if e.get("type") == "user_message"] or covered
    if (
        not cutoff
        or not prior
        or any(
            selected.get(event["turn_index"]) != event["branch_id"] for event in prior
        )
    ):
        return None
    targets = [
        event
        for event in openers
        if event.get("turn_index") in selected
        and selected[event["turn_index"]] == event.get("branch_id")
        and (before_turn is None or event["turn_index"] == before_turn)
    ]
    if not (before_turn is None and path == selected) and not any(
        event.get("event_id", 0) > cutoff for event in targets
    ):
        return None
    return max(event["turn_index"] for event in prior)


# Events of a message that reached the model after the question of its turn.
_JOINED_EVENTS = frozenset(
    {
        "inbound_message",
        "user_input_injected",
        "background_result",
        "activity:background_result",
    }
)


def _answered_in_parts(kinds: list[str]) -> bool:
    """Whether a turn with these events held more than its question and one answer.

    Results of tools count in the text formats, where they are user-role messages.
    """
    return (
        kinds.count("processing_start") > 1
        or not _JOINED_EVENTS.isdisjoint(kinds)
        or "tool_call" in kinds
        and "assistant_tool_calls" not in kinds
    )


def _began_mid_answer(events: list[dict], turn: int, branch: int) -> bool:
    """Whether ``branch`` answers again a question that was answered in parts."""
    questions: dict[int, Any] = {}
    kinds: dict[int, list[str]] = {}
    for event in events:
        other = event.get("branch_id")
        if event.get("turn_index") != turn or type(other) is not int:
            continue
        if event.get(STUB_FLAG):
            raise StandInNeededError
        if event.get("type") == "user_message":
            questions.setdefault(other, event.get("content"))
        kinds.setdefault(other, []).append(str(event.get("type")))
    return branch in questions and any(
        other < branch
        and content == questions[branch]
        and _answered_in_parts(kinds[other])
        for other, content in questions.items()
    )


def _lacks_turns(record: dict, events: list[dict]) -> bool:
    """Whether a turn answered again on the record's path is gone from its messages."""
    held: set[tuple[int, int]] = set()
    for message in record["messages"]:
        metadata = message.get("metadata") or {}
        if is_summary(message):
            inputs = compact_source_path_from_event(metadata)
            if inputs is None:
                return False
            held |= inputs
        elif message["role"] == "user" and metadata.get("kind") != "tool_results":
            pair = (metadata.get("turn_index"), metadata.get("branch_id"))
            if None in pair and metadata.get("origin_known") is not False:
                return False
            held.add(pair)
    path = {tuple(pair) for pair in record["path"]}
    # What was rewound is gone on purpose.
    cutoff = max(
        (
            event["event_id"]
            for event in events
            if event.get("type") == REWOUND_EVENT
            and event.get("event_id", 0) <= record["watermark"]
            and (event.get("turn_index"), event.get("branch_id")) in path
        ),
        default=0,
    )
    cutoff = max(cutoff, record.get("context_cutoff_event_id", 0))
    gone = path - held
    missing = {
        pair
        for event in events
        if event.get("type") == "user_message"
        and cutoff < event.get("event_id", 0) <= record["watermark"]
        and (pair := (event.get("turn_index"), event.get("branch_id"))) in gone
    }
    return bool(missing) and _began_mid_answer(events, *min(missing))


def _summarized_results(
    record: dict, messages: list[dict], events: list[dict]
) -> set[int]:
    """Result events of jobs a compacted checkpoint no longer mentions.

    Covers only results recorded on the checkpoint's own path at or below
    its watermark; a job still announced or pending in it is not included.
    """
    if not any(is_summary(message) for message in messages):
        return set()
    mentioned = set(delivered_jobs(messages))
    for message in messages:
        metadata = message.get("metadata") or {}
        mentioned.update(
            str(value)
            for value in (
                message.get("tool_call_id"),
                metadata.get("job_id"),
                metadata.get("call_id"),
                *(call.get("id") for call in message.get("tool_calls") or []),
            )
            if value
        )
    provider_ids = {
        job_of(event): str(event.get("tool_call_id") or "")
        for event in events
        if event.get("type") == "tool_call"
    }
    own_pairs = {tuple(pair) for pair in record["path"]}
    summarized = set()
    for event in events:
        if (
            event.get("type") != "tool_result"
            or event.get("event_id", 0) > record["watermark"]
            or (event.get("turn_index"), event.get("branch_id")) not in own_pairs
        ):
            continue
        job = job_of(event)
        names = {job, str(event.get("tool_call_id") or ""), provider_ids.get(job, "")}
        if not (names - {""}) & mentioned:
            summarized.add(event["event_id"])
    return summarized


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


def _repair_checkpoint_results(
    messages: list[dict],
    events: list[dict],
    selected: dict[int, int],
    live_ids: set[int],
    covered: set[int],
    tail_ids: set[int],
    cutoff: int,
    watermark: int,
    replay: Callable,
) -> None:
    """Replace unique pending slots with checkpointed results outside the replay tail."""
    calls, results, slots, announcements = {}, {}, {}, {}
    tool_counts = {}
    delivered = delivered_jobs(messages)
    for message in messages:
        if message.get("role") != "assistant":
            continue
        for call in message.get("tool_calls") or []:
            identity = str(call.get("id") or "")
            announcements[identity] = announcements.get(identity, 0) + 1
    for index, message in enumerate(messages):
        if message.get("role") != "tool":
            continue
        provider_id = str(message.get("tool_call_id") or "")
        tool_counts[provider_id] = tool_counts.get(provider_id, 0) + 1
        metadata = message.get("metadata") or {}
        if metadata.get("tool_result_phase") != "pending":
            continue
        job = job_of(metadata)
        if job and job not in delivered and provider_id not in delivered:
            slots.setdefault(job, []).append(index)
    if not slots:
        return
    provider_owners: dict[str, set[str]] = {}
    for event in events:
        kind = event.get("type")
        if kind not in {"tool_call", "tool_result"}:
            continue
        job = job_of(event)
        event_id = event.get("event_id")
        if (
            type(event_id) is int
            and event_id > cutoff
            and event_id in live_ids
            and event_id not in covered
        ):
            provider_id = str(event.get("tool_call_id") or job)
            provider_owners.setdefault(provider_id, set()).add(job)
        if job in slots:
            evidence = calls if kind == "tool_call" else results
            evidence.setdefault(job, []).append(event)
    for job, indices in slots.items():
        if (
            len(indices) != 1
            or len(calls.get(job, [])) != 1
            or len(results.get(job, [])) != 1
        ):
            continue
        call, result = calls[job][0], results[job][0]
        call_id, result_id = call.get("event_id"), result.get("event_id")
        if (
            type(call_id) is not int
            or type(result_id) is not int
            or call_id not in live_ids
            or call_id in covered
            or result_id in covered
            or call_id in tail_ids
            or result_id in tail_ids
            or not cutoff < call_id < result_id <= watermark
        ):
            continue
        index = indices[0]
        provider_id = str(call.get("tool_call_id") or job)
        if (
            job in delivered
            or provider_id in delivered
            or str(messages[index].get("tool_call_id") or "") != provider_id
            or announcements.get(provider_id) != 1
            or tool_counts.get(provider_id) != 1
            or provider_owners.get(provider_id) != {job}
        ):
            continue
        settled = [
            message
            for message in replay(
                [call, result],
                branch_view=selected,
                include_metadata=True,
                resumable=True,
            )
            if message.get("role") == "tool"
            and str(message.get("tool_call_id") or "") == provider_id
            and str((message.get("metadata") or {}).get("job_id") or "") == job
            and (message.get("metadata") or {}).get("result_event_id") == result_id
        ]
        if len(settled) == 1:
            messages[index] = settled[0]
            delivered.update((job, provider_id))


# Events that put model-visible content of a turn into its replay.
_CONTENT_EVENTS = frozenset(
    {
        "text_chunk",
        "text",
        "assistant_reasoning",
        "assistant_tool_calls",
        "assistant_message",
        "assistant_image",
        "user_message",
        "tool_call",
    }
)
_STREAMED_EVENTS = _CONTENT_EVENTS - {"user_message", "assistant_message", "tool_call"}
_INPUT_EVENTS = frozenset(
    {"assistant_round_start", "user_input_injected", "inbound_message"}
)
# Events of a message that somebody sent; ``user_input`` is told by its ``user_message``.
_MESSAGE_EVENTS = frozenset({"user_message", "user_input_injected", "inbound_message"})
_REWRITE_EVENTS = frozenset(
    {"compact_complete", "compact_replace", "context_cleared", REWOUND_EVENT}
)


def _call_ids(message: dict) -> list[str]:
    return [str(call.get("id") or "") for call in message.get("tool_calls") or []]


def _missing_inbound(record: dict, events: list[dict]) -> int | None:
    """Id of the last covered inbound message when the record does not hold it."""
    pair = tuple(record["path"][-1])
    for message in record["messages"]:
        summed_up = compact_source_path_from_event(message.get("metadata") or {})
        if is_summary(message) and pair in (summed_up or ()):
            return None
    after_cut = record.get("context_cutoff_event_id", 0)
    last = next(
        (
            event
            for event in reversed(events)
            if after_cut < event.get("event_id", 0) <= record["watermark"]
            and (event.get("turn_index"), event.get("branch_id")) == pair
            and event.get("type") in _CONTENT_EVENTS | _INPUT_EVENTS
        ),
        None,
    )
    if last is None or last["type"] != "inbound_message":
        return None
    text = last.get("content")
    read = [
        render_content_text(message.get("content"))
        for message in record["messages"][_last_reply(record["messages"]) :]
        if message["role"] == "user"
    ]
    if not isinstance(text, str):
        return None
    came = _inputs_since_reply(record, events)
    held = sum(one.count(text) for one in read)
    return None if held >= sum(one.count(text) for one in came) else last["event_id"]


def _inputs_since_reply(record: dict, events: list[dict]) -> list[str]:
    """What the log has from others since the last answer the record covers."""
    path = {tuple(pair) for pair in record["path"]}
    after_cut = record.get("context_cutoff_event_id", 0)
    texts: list[str] = []
    for event in reversed(events):
        if (
            not after_cut < event.get("event_id", 0) <= record["watermark"]
            or (event.get("turn_index"), event.get("branch_id")) not in path
        ):
            continue
        kind = event.get("type")
        if kind in _CONTENT_EVENTS and kind != "user_message":
            break
        if kind in _MESSAGE_EVENTS:
            texts.append(render_content_text(event.get("content")))
    return texts


def _before_missing_input(record: dict, events: list[dict]) -> int:
    """The watermark, moved below the last turn's user message if it is missing.

    A turn's input is recorded before it joins the conversation, so a
    checkpoint saved in between covers an input its messages do not hold.
    """
    watermark, pair = record["watermark"], tuple(record["path"][-1])
    inbound = _missing_inbound(record, events)
    if inbound is not None:
        watermark = inbound - 1
    covered = [
        event
        for event in events
        if (event.get("turn_index"), event.get("branch_id")) == pair
        and event.get("event_id", 0) <= watermark
        and event.get("type") in _CONTENT_EVENTS | {"assistant_round_start"}
    ]
    if [event["type"] for event in covered] != ["user_message"]:
        return watermark
    opening = covered[0]["event_id"]
    if record.get("context_cutoff_event_id", 0) >= opening:
        return watermark
    for message in record["messages"]:
        metadata = message.get("metadata") or {}
        if is_summary(message):
            if pair in (compact_source_path_from_event(metadata) or ()):
                return watermark
        elif message["role"] == "user" and metadata.get("kind") != "tool_results":
            origin = (metadata.get("turn_index"), metadata.get("branch_id"))
            if None in origin or origin == pair:
                return watermark
    return opening - 1


class _Round(NamedTuple):
    """One model round of a turn as the log shows it."""

    start: dict
    reply: dict | None
    calls: list[str]


def _rounds(events: list[dict]) -> list[_Round]:
    rounds: list[_Round] = []
    for event in events:
        etype = event.get("type")
        if etype == "assistant_round_start":
            rounds.append(_Round(event, None, []))
        elif not rounds:
            continue
        elif etype == "tool_call":
            call = event.get("tool_call_id") or event.get("call_id")
            rounds[-1].calls.append(str(call or ""))
        elif (
            etype == "assistant_message"
            and event.get("round_start_event_id") == rounds[-1].start["event_id"]
        ):
            calls = _call_ids(event.get("message") or {})
            rounds[-1] = rounds[-1]._replace(reply=event, calls=calls)
    return rounds


def _last_reply(messages: list[dict]) -> int:
    """Index of the last assistant message after the first message, or 0."""
    return next(
        (
            index
            for index in range(len(messages) - 1, 0, -1)
            if messages[index].get("role") == "assistant"
        ),
        0,
    )


def _covered_watermark(
    messages: list[dict], rounds: list[_Round], watermark: int
) -> int:
    """The watermark, moved up to the last round ``messages`` already hold.

    Only call ids identify a round begun after the watermark.
    """
    calls = _call_ids(messages[_last_reply(messages)]) if messages else []
    before = [r for r in rounds if r.start["event_id"] <= watermark]
    if not calls or before and set(before[-1].calls) & set(calls):
        return watermark
    for held in rounds[len(before) :]:
        if held.calls and set(held.calls) <= set(calls):
            return (held.reply or held.start)["event_id"]
    return watermark


def _ends_with_reply(messages: list[dict], index: int) -> bool:
    """Whether only its own calls' placeholders follow the reply at ``index``."""
    calls = _call_ids(messages[index])
    return all(
        message.get("role") == "tool"
        and message.get("tool_call_id") in calls
        and (message.get("metadata") or {}).get("tool_result_phase") == "pending"
        for message in messages[index + 1 :]
    )


def _holds_unfinished_round(
    messages: list[dict], last: int, rounds: list[_Round]
) -> bool:
    """Whether the reply at ``last`` is that of the last, unfinished round."""
    reply = messages[last]
    if is_summary(reply) or not _ends_with_reply(messages, last):
        return False
    calls = _call_ids(reply)
    if not set(rounds[-1].calls) <= set(calls):
        return False
    previous = rounds[-2].reply if len(rounds) > 1 else None
    if previous is None:
        return True
    earlier = previous.get("message") or {}
    return calls != _call_ids(earlier) or (reply.get("content") or "") != (
        earlier.get("content") or ""
    )


def _reopen_round(
    messages: list[dict], events: list[dict], watermark: int
) -> list[dict] | None:
    """Cut a checkpoint saved mid-turn before its last model round.

    ``events`` are the live events of that turn. Returns those to replay after
    the cut, or None when the log does not show where the round begins.
    """
    rounds = _rounds(events)
    watermark = _covered_watermark(messages, rounds, watermark)
    rounds = [r for r in rounds if r.start["event_id"] <= watermark]
    if not rounds:
        opening = _CONTENT_EVENTS - {"user_message"} | {"assistant_round_start"}
        first = next((e for e in events if e.get("type") in opening), None)
        if first is not None and first["type"] != "assistant_round_start":
            return None
        return [event for event in events if event["event_id"] > watermark]
    current = rounds[-1]
    start = current.start["event_id"]
    last = _last_reply(messages)
    held_reply = None
    if current.reply is None:
        if last and _holds_unfinished_round(messages, last, rounds):
            held_reply = messages[last]
            del messages[last:]
    else:
        finished = current.reply["event_id"] <= watermark
        reply = current.reply.get("message") or {}
        held = (
            last
            and _call_ids(messages[last]) == current.calls
            and (
                bool(current.calls)
                or (messages[last].get("content") or "") == (reply.get("content") or "")
            )
        )
        # Only a round's own reply can end a checkpoint taken before the round did.
        if held and (finished or _ends_with_reply(messages, last)):
            del messages[last:]
        elif finished:
            # The summary already stands for the round.
            start = watermark + 1
    reopened = [
        event
        for event in events
        if event["event_id"] > watermark
        or event["event_id"] >= start
        and not str(event.get("type")).startswith("compact_")
        and event.get("type") not in _REWRITE_EVENTS | {"system_prompt_set"}
    ]
    if held_reply is None:
        return reopened
    return _with_reply(reopened, start, held_reply)


def _with_reply(events: list[dict], start: int, reply: dict) -> list[dict]:
    """Stand ``reply`` in for the pieces the log has of the round at ``start``."""
    result = []
    inside = False
    for event in events:
        if event["event_id"] == start:
            inside = True
            event = {
                **event,
                "type": "assistant_message",
                "message": reply,
                "_assistant_projected": True,
            }
        elif event.get("type") in {"assistant_round_start", "user_message"}:
            inside = False
        elif inside and event.get("type") in _STREAMED_EVENTS:
            continue
        result.append(event)
    return result


def _called_later(event: dict, before_turn: int | None) -> bool:
    """Whether ``event`` is a call made after the history that is asked for."""
    turn = event.get("turn_index")
    return (
        before_turn is not None
        and event.get("type") == "tool_call"
        and isinstance(turn, int)
        and turn >= before_turn
    )


def _holds_result(
    messages: list[dict], jobs: Collection[str], events: list[dict]
) -> bool:
    """Whether ``messages`` already give the result of one of ``jobs``."""
    if not jobs:
        return False
    words = running_words(events)
    results = [
        message
        for message in messages
        if message.get("role") != "tool"
        or (message.get("tool_call_id"), message.get("content")) not in words
    ]
    return not delivered_jobs(results).isdisjoint(jobs)


def _lacks_a_call(
    messages: list[dict], calls: list[dict], summarized: set[str]
) -> bool:
    """Whether a turn that ``messages`` hold made a call they do not show.

    A checkpoint saved while a stopped call has no answer yet is without that call.
    """
    held = {call for message in messages for call in _call_ids(message)}
    turns = {
        (metadata.get("turn_index"), metadata.get("branch_id"))
        for message in messages
        if message["role"] == "user" and (metadata := message.get("metadata") or {})
    }
    return any(
        (event.get("turn_index"), event.get("branch_id")) in turns
        and event.get("tool_call_id")
        and event["tool_call_id"] not in held
        and job_of(event) not in summarized
        for event in calls
    )


def prepare_snapshot(
    store: Any,
    namespace: str,
    events: list[dict],
    selected: dict[int, int],
    *,
    replay: Callable,
    needs_replay: Callable,
    before_turn: int | None = None,
    records: list[dict] | None = None,
    parent_paths: dict[int, tuple[tuple[int, int], ...]] | None = None,
    keep_delivered_pending: bool = False,
    replay_without_candidate: bool = True,
) -> dict | None:
    """Restore a checkpoint prefix; supplied paths match unchanged raw events and order.

    ``keep_delivered_pending`` preserves already-delivered background placeholders
    and repairs unambiguous completed slots in intact exact or continued checkpoints.
    Truncated and divergent views still require replay of pending results.
    ``replay_without_candidate=False`` returns None when no checkpoint qualifies,
    instead of replaying the events after a context cutoff.
    """
    if records is None:
        records = load_records(store, namespace)
    if not records:
        return None
    events = as_function_calls(events)
    # Every recorded turn counts: trigger- and background-opened turns have no
    # user_message yet still sit on a checkpoint's branch path.
    raw_pairs = {
        (event.get("turn_index"), event.get("branch_id"))
        for event in events
        if type(event.get("turn_index")) is int and type(event.get("branch_id")) is int
    }
    paths = index_parent_paths(events) if parent_paths is None else parent_paths
    live_ids = select_live_event_ids(events, branch_view=selected, parent_paths=paths)
    covered = compact_covered_event_ids(events, selected, parent_paths=paths)
    latest = max((event.get("event_id", 0) for event in events), default=0)
    live_events = [event for event in events if event.get("event_id") in live_ids]
    users = [event for event in events if event.get("type") == "user_message"]
    openers = _turn_openers(events)
    open_results = [
        event
        for event in events
        if event.get("type") == "tool_result" and event.get("event_id") not in covered
    ]
    open_calls = [
        event
        for event in live_events
        if event.get("type") == "tool_call" and event.get("event_id") not in covered
    ]
    # Checkpoint paths record only real turns; pre-turn events sit at (0, 0).
    path_view = {t: b for t, b in selected.items() if t > 0 and b > 0}
    user_pairs = {(event.get("turn_index"), event.get("branch_id")) for event in users}
    best, best_rank, repairs = None, None, []
    # Newest first: a later record is only examined while it can still rank higher.
    for record in sorted(records, key=lambda item: item["watermark"], reverse=True):
        # A turn the view leaves unselected that has no user message (or was
        # never recorded) cannot diverge from the view, so it does not count.
        path = [
            pair
            for pair in record["path"]
            if pair[0] in path_view or tuple(pair) in user_pairs
        ]
        if len(path) != len(record["path"]):
            record = {**record, "path": path}
        if not set(map(tuple, record["path"])).issubset(raw_pairs) or (
            record["watermark"] > latest
            and not _fresh(store, namespace, events, record["watermark"])
        ):
            continue
        if before_turn is None and record["path"]:
            watermark = _before_missing_input(record, events)
            record = {**record, "watermark": watermark}
        cutoff = record.get("context_cutoff_event_id", 0)
        boundary_turn = _boundary_turn(record, openers, path_view, before_turn)
        if cutoff:
            if boundary_turn is None:
                continue
            repairs.append((boundary_turn, record["watermark"], cutoff, record))
        if _lacks_turns(record, events):
            continue
        prefix = _prefix(
            record, path_view, before_turn, empty_boundary=boundary_turn is not None
        )
        if prefix is None:
            continue
        messages, last_turn, intact_lineage = prefix
        last_turn = max(last_turn, boundary_turn or 0)
        rank = (last_turn, record["watermark"])
        if best is not None and rank <= best_rank:
            continue
        whole = intact_lineage and record["path"] == sorted(
            [t, b] for t, b in path_view.items()
        )
        if whole and not any(
            message["role"] != "system" for message in record["messages"]
        ):
            cutoff = max(cutoff, record["watermark"])
        if cutoff:
            repairs.append((last_turn, record["watermark"], cutoff, record))
        if whole:
            tail = [
                event
                for event in live_events
                if event.get("event_id", 0) > record["watermark"]
            ]
        else:
            tail = [
                event
                for event in live_events
                if type(event.get("turn_index")) is int
                and event["turn_index"] > last_turn
                and (before_turn is None or event["turn_index"] < before_turn)
            ]
        late_turns = {
            event.get("turn_index", last_turn)
            for event in live_events
            if event.get("event_id", 0) > record["watermark"]
            and event.get("type") in _CONTENT_EVENTS | _REWRITE_EVENTS
            and event.get("turn_index", last_turn) <= last_turn
        }
        if late_turns:
            # The checkpoint was saved mid-turn: its last turn went on after it.
            if late_turns != {last_turn} or before_turn is not None:
                continue
            if not intact_lineage:
                continue
            reopened = _reopen_round(
                messages,
                [
                    event
                    for event in live_events
                    if event.get("turn_index") == last_turn
                ],
                record["watermark"],
            )
            if reopened is None:
                continue
            replayed = {
                event["event_id"]: event
                for event in tail
                if event.get("turn_index") != last_turn
            }
            replayed.update((event["event_id"], event) for event in reopened)
            tail = [
                replayed[event["event_id"]]
                for event in events
                if event.get("event_id") in replayed
            ]
            jobs = {job_of(e) for e in reopened if e.get("type") == "tool_call"}
            if any(
                event.get("type") == "tool_result"
                and job_of(event) in jobs
                and event.get("event_id") not in replayed
                for event in events
            ):
                continue
        if any(
            event.get("type") in _REWRITE_EVENTS | {"system_prompt_set"}
            for event in tail
        ):
            continue
        if keep_delivered_pending and intact_lineage:
            tail_ids = {event.get("event_id") for event in tail}
            _repair_checkpoint_results(
                messages,
                events,
                selected,
                live_ids,
                covered,
                tail_ids,
                cutoff,
                record["watermark"],
                replay,
            )
        told = ended_jobs(tail)
        if _holds_result(messages, told, events):
            # The tail would give the model a result a second time.
            continue
        delivered = delivered_jobs(messages) if keep_delivered_pending else set()
        delivered |= told
        pending = {
            job
            for message in messages
            if (metadata := message.get("metadata") or {}).get("tool_result_phase")
            == "pending"
            and (job := job_of(metadata))
            and job not in delivered
            and str(message.get("tool_call_id") or "") not in delivered
        }
        if any(job_of(event) in pending for event in open_results):
            continue
        replayed_tail = replay(
            tail, branch_view=selected, include_metadata=True, resumable=True
        )
        messages.extend(join_loose_slips(messages, replayed_tail))
        if before_turn is not None:
            call_ids = {
                call.get("id")
                for message in messages
                for call in message.get("tool_calls") or []
            }
            if any(
                event.get("event_id", 0) > cutoff
                and event.get("turn_index", before_turn) < before_turn
                and (event.get("tool_call_id") or event.get("call_id")) not in call_ids
                for event in open_calls
            ):
                continue
        summarized = _summarized_results(record, messages, events)
        if intact_lineage and _lacks_a_call(
            messages,
            open_calls,
            {job_of(e) for e in events if e.get("event_id") in summarized},
        ):
            continue
        if not whole:
            summarized = set()
        checked_events = [
            event
            for event in events
            if event.get("type") != "tool_result"
            and not _called_later(event, before_turn)
            or event.get("type") == "tool_result"
            and event.get("event_id", 0) > cutoff
            and event.get("event_id") not in summarized
        ]
        if needs_replay(checked_events, selected, snapshot=messages):
            continue
        best_rank = rank
        best = {
            "messages": messages,
            "compact_state": record["compact_state"],
            "context_cutoff_event_id": cutoff,
            "selected": selected,
        }
    if best is None:
        if not repairs or not replay_without_candidate:
            return None
        _, _, cutoff, record = max(repairs, key=lambda repair: repair[:2])
        messages = [
            deepcopy(message)
            for message in record["messages"]
            if message["role"] == "system"
        ]
        replayed_tail = replay_context(
            events, selected, cutoff, before_turn, replay, parent_paths
        )
        messages.extend(join_loose_slips(messages, replayed_tail))
        return {
            "messages": messages,
            "compact_state": replayed_compact_state(messages),
            "context_cutoff_event_id": cutoff,
            "selected": selected,
        }
    return best
