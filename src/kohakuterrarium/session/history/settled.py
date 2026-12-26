"""Replay a log with each result of a tool where its call stands."""

from collections.abc import Collection, Iterable
from typing import Any

from kohakuterrarium.session.command_answers import COMMAND_ANSWERS
from kohakuterrarium.utils.progress import work_done
from kohakuterrarium.core.conversation.locator import TOOL_FEEDBACK_KIND
from kohakuterrarium.core.conversation.settled_identity import (
    delivered_jobs,
    pending_snapshot_jobs,
    result_identities,
    result_is_final,
    says_running,
)
from kohakuterrarium.session.history.replay import (
    compact_covered_event_ids,
    index_parent_paths,
    normalize_resumable_events,
    normalize_tool_call_events,
    replay_conversation,
    select_live_event_ids,
)
from kohakuterrarium.session.history.subagent_calls import as_function_calls
from kohakuterrarium.session.history.told import JOB_TOLD
from kohakuterrarium.session.store.events.carried import is_repeated
from kohakuterrarium.session.store.events.digest import job_of


def include_settled_tool_results(
    events: list[dict[str, Any]],
    live_event_ids: set[int],
    *,
    covered_event_ids: set[int] | None = None,
) -> list[dict[str, Any]]:
    """Attach completed results to retained calls without rewriting settled pairs."""
    live_events = [
        event
        for event in events
        if not isinstance(event.get("event_id"), int)
        or event["event_id"] in live_event_ids
    ]
    identities = {id(event): job_of(event) for event in live_events}
    live_call_turns: dict[str, Any] = {}
    live_call_provider_ids: dict[str, Any] = {}
    for event in live_events:
        if event.get("type") == "tool_call" and (identity := identities[id(event)]):
            if identity not in live_call_turns:
                live_call_turns[identity] = event.get("turn_index")
                live_call_provider_ids[identity] = event.get("tool_call_id")
    live_result_ids: set[str] = {
        identity
        for event in live_events
        if event.get("type") == "tool_result" and (identity := identities[id(event)])
    }
    all_call_counts: dict[str, int] = {}
    for event in events:
        if event.get("type") == "tool_call" and (identity := job_of(event)):
            all_call_counts[identity] = all_call_counts.get(identity, 0) + 1
    late_results: dict[str, dict[str, Any]] = {}
    for event in events:
        if event.get("type") != "tool_result":
            continue
        identity = job_of(event)
        eid = event.get("event_id")
        if eid in (covered_event_ids or ()):
            continue
        if (
            identity
            and all_call_counts.get(identity) == 1
            and identity in live_call_turns
            and identity not in live_result_ids
            and (
                event.get("tool_call_id") is None
                or event.get("tool_call_id") == live_call_provider_ids.get(identity)
            )
            and identity not in late_results
        ):
            projected = dict(event)
            projected["_source_event_id"] = projected.pop("event_id", None)
            projected["_settled_from_call"] = True
            late_results[identity] = projected
        elif (
            identity
            and identity in live_call_turns
            and isinstance(eid, int)
            and eid in live_event_ids
            and (
                event.get("tool_call_id") is None
                or event.get("tool_call_id") == live_call_provider_ids.get(identity)
            )
            and identity not in late_results
        ):
            # Live results recorded in later turns are paired at their call.
            call_turn = live_call_turns[identity]
            result_turn = event.get("turn_index")
            if (
                isinstance(call_turn, int)
                and isinstance(result_turn, int)
                and result_turn > call_turn
            ):
                projected = dict(event)
                projected["_source_event_id"] = projected.pop("event_id", None)
                projected["_settled_from_call"] = True
                late_results[identity] = projected
    identity_counts: dict[str, tuple[int, int]] = {}
    for event in live_events:
        etype = event.get("type")
        if etype not in {"tool_call", "tool_result"}:
            continue
        identity = identities[id(event)]
        calls, results = identity_counts.get(identity, (0, 0))
        identity_counts[identity] = (
            calls + int(etype == "tool_call"),
            results + int(etype == "tool_result"),
        )
    rounds: dict[int, int] = {}
    round_index = 0
    boundary_index = 0
    boundaries: dict[int, int] = {}
    call_info: dict[str, tuple[int, int, str]] = {}
    for index, event in enumerate(live_events):
        if event.get("type") == "assistant_round_start":
            round_index += 1
        if event.get("type") in {
            "user_message",
            "user_input_injected",
            "inbound_message",
            "compact_complete",
            "compact_replace",
        }:
            boundary_index += 1
        rounds[index] = round_index
        boundaries[index] = boundary_index
        if event.get("type") == "tool_call":
            identity = identities[id(event)]
            if identity and identity_counts.get(identity) == (1, 1):
                call_info[identity] = (
                    index,
                    round_index,
                    str(event.get("tool_call_id") or identity),
                )
    provider_owners: dict[tuple[int, str], set[str]] = {}
    for index, event in enumerate(live_events):
        if event.get("type") == "tool_call":
            identity = identities[id(event)]
            provider_id = str(event.get("tool_call_id") or identity)
            provider_owners.setdefault((boundaries[index], provider_id), set()).add(
                identity
            )
    candidates: dict[str, int] = {}
    for index, event in enumerate(live_events):
        if event.get("type") != "tool_result" or event.get("event_id") in (
            covered_event_ids or ()
        ):
            continue
        identity = identities[id(event)]
        call = call_info.get(identity)
        if (
            call is None
            or identity in late_results
            or len(provider_owners[(boundaries[call[0]], call[2])]) != 1
        ):
            continue
        call_index, call_round, _ = call
        result_provider_id = event.get("tool_call_id")
        call_provider_id = live_events[call_index].get("tool_call_id")
        if result_provider_id is not None and result_provider_id != call_provider_id:
            continue
        if (
            index > call_index
            and boundaries[index] == boundaries[call_index]
            and rounds[index] > call_round
            and event.get("turn_index") == live_events[call_index].get("turn_index")
            and isinstance(event.get("turn_index"), int)
        ):
            candidates[identity] = index
    starts: dict[int, list[str]] = {}
    for identity in candidates:
        starts.setdefault(call_info[identity][0], []).append(identity)
    anchor_for: dict[str, int] = {}
    invalid: set[str] = set()
    pending: dict[str, str] = {}
    call_group: list[int] = []
    for index, event in enumerate(live_events):
        etype = event.get("type")
        canonical = event.get("message") if etype == "assistant_message" else None
        is_announcement = etype == "assistant_tool_calls" or (
            isinstance(canonical, dict) and canonical.get("tool_calls")
        )
        if etype == "tool_call":
            call_group.append(index)
        elif etype == "subagent_call":
            pass
        elif not is_announcement:
            if pending and len(call_group) > 1:
                invalid.update(pending.values())
                pending.clear()
            if pending and etype not in {
                "assistant_round_start",
                "assistant_message",
                "plugin_hook_timing",
                *COMMAND_ANSWERS,
                "processing_start",
                "processing_end",
                "background_result",
                "tool_result",
                JOB_TOLD,
                "user_message",
                "user_input_injected",
                "inbound_message",
                "compact_complete",
                "compact_replace",
            }:
                invalid.update(pending.values())
                pending.clear()
            call_group.clear()
        for identity in starts.get(index, ()):
            pending[call_info[identity][2]] = identity
        if is_announcement and pending:
            calls = (
                canonical.get("tool_calls") if canonical else event.get("tool_calls")
            )
            announced = {str(call.get("id") or "") for call in calls or []}
            matched = announced & pending.keys()
            group_provider_ids = {
                str(
                    live_events[pos].get("tool_call_id")
                    or identities[id(live_events[pos])]
                )
                for pos in call_group
            }
            if not matched or (
                not pending.keys() <= announced or not group_provider_ids <= announced
            ):
                invalid.update(pending.values())
                pending.clear()
            else:
                for provider_id in matched:
                    identity = pending.pop(provider_id)
                    anchor_for[identity] = index
            call_group.clear()
        if (
            event.get("type")
            in {
                "assistant_round_start",
                "user_message",
                "user_input_injected",
                "inbound_message",
                "compact_complete",
                "compact_replace",
            }
            and pending
        ):
            for identity in pending.values():
                anchor_for[identity] = call_info[identity][0]
            pending.clear()
    for identity in pending.values():
        anchor_for[identity] = call_info[identity][0]
    for identity in invalid:
        candidates.pop(identity, None)
    grouped: dict[int, list[dict[str, Any]]] = {}
    remove: set[int] = set()
    for identity, result_index in candidates.items():
        projected = dict(live_events[result_index])
        projected["_source_event_id"] = projected.pop("event_id", None)
        projected["_settled_from_call"] = True
        grouped.setdefault(anchor_for[identity], []).append(projected)
        remove.add(result_index)
    replay_events: list[dict[str, Any]] = []
    for index, event in enumerate(live_events):
        identity = identities[id(event)]
        if index in remove or (
            event.get("type") == "tool_result" and identity in late_results
        ):
            continue
        replay_events.append(event)
        if event.get("type") == "tool_call" and identity in late_results:
            replay_events.append(late_results[identity])
        replay_events.extend(grouped.get(index, ()))
    return replay_events


def replay_with_settled_tools(
    events: list[dict[str, Any]],
    *,
    branch_view: dict[int, int] | None = None,
    include_metadata: bool = False,
    resumable: bool = False,
) -> list[dict[str, Any]]:
    """Replay a branch, keeping completed results with their live calls."""
    events = as_function_calls(events)
    parent_paths = index_parent_paths(events)
    live_event_ids = select_live_event_ids(
        events, branch_view=branch_view, parent_paths=parent_paths
    )
    covered_ids = compact_covered_event_ids(
        events, branch_view, parent_paths=parent_paths
    )
    work_done(1, 4)
    replay_events = include_settled_tool_results(
        events, live_event_ids, covered_event_ids=covered_ids
    )
    work_done(2, 4)
    if resumable:
        replay_events = normalize_resumable_events(
            replay_events, covered_event_ids=covered_ids
        )
    else:
        replay_events = normalize_tool_call_events(
            replay_events, covered_event_ids=covered_ids
        )
    work_done(3, 4)
    return replay_conversation(
        replay_events,
        branch_view=branch_view,
        include_metadata=include_metadata,
        as_told=True,
    )


def snapshot_needs_settled_tool_replay(
    events: list[dict],
    branch_view: dict[int, int] | None,
    snapshot: list[dict] | None = None,
) -> bool:
    """Whether the snapshot still lacks a completed result for a live call."""
    if not events:
        return False
    events = as_function_calls(events)
    parent_paths = index_parent_paths(events)
    live_ids = select_live_event_ids(
        events, branch_view=branch_view, parent_paths=parent_paths
    )
    covered_ids = compact_covered_event_ids(
        events, branch_view, parent_paths=parent_paths
    )
    projected = include_settled_tool_results(
        events, live_ids, covered_event_ids=covered_ids
    )
    needed: dict[str, set[str]] = {}
    provider_ids: dict[str, str] = {}
    alias_owners: dict[str, set[str]] = {}
    for event in projected:
        if event.get("type") != "tool_call":
            continue
        job_id = job_of(event)
        provider_id = str(event.get("tool_call_id") or "")
        if job_id:
            alias_owners.setdefault(job_id, set()).add(job_id)
            if provider_id:
                provider_ids[job_id] = provider_id
                alias_owners.setdefault(provider_id, set()).add(job_id)
    pending_jobs = pending_snapshot_jobs(snapshot or [], alias_owners)
    for event in projected:
        if event.get("type") != "tool_result" or event.get("event_id") in covered_ids:
            continue
        job_id = job_of(event)
        if not job_id or job_id not in alias_owners:
            continue
        names = {
            job_id,
            provider_ids.get(job_id, ""),
            str(event.get("tool_call_id") or ""),
        }
        names.discard("")
        if not event.get("_settled_from_call") and job_id not in pending_jobs:
            continue
        needed[job_id] = names
        for name in names:
            alias_owners.setdefault(name, set()).add(job_id)
    if not needed:
        return False
    if not snapshot:
        return True
    present: set[str] = set()
    for message in snapshot:
        identities = result_identities(message)
        if not identities:
            continue
        if not result_is_final(message):
            continue
        for identity in identities:
            owners = alias_owners.get(identity, set())
            if len(owners) == 1:
                present.update(owners & needed.keys())
    return any(job_id not in present for job_id in needed)


def awaited_answers(
    metadata: Iterable[dict[str, Any]], told: Collection[str] = ()
) -> dict[str, int]:
    """The jobs that an answer says are running, and the place of that answer.

    ``metadata`` is that of each message of a conversation. A job whose end one of them
    hands over is not awaited, nor one of ``told``.
    """
    found: dict[str, int] = {}
    ended = set(told)
    for at, one in enumerate(metadata):
        if one.get("kind") == TOOL_FEEDBACK_KIND:
            ended.update(map(str, one.get("job_ids") or ()))
        elif one.get("tool_result_phase") == "pending" and one.get("job_id"):
            found[str(one["job_id"])] = at
    return {job: at for job, at in found.items() if job not in ended}


def awaited_in(messages: list[dict[str, Any]]) -> tuple[dict[str, int], dict[str, int]]:
    """:func:`awaited_answers` of saved ``messages``; and those that an earlier KT took
    for the end of the job, though they say that it runs."""
    known = [one.get("metadata") or {} for one in messages]
    told = delivered_jobs([one for one in messages if one.get("role") == "user"])
    taken = [
        (
            {**metadata, "tool_result_phase": "pending"}
            if one.get("role") == "tool"
            and metadata.get("tool_result_phase") == "final"
            and says_running(one)
            else {k: metadata[k] for k in ("kind", "job_ids") if k in metadata}
        )
        for one, metadata in zip(messages, known)
    ]
    return awaited_answers(known, told), awaited_answers(taken, told)


def settled_answers(
    events: list[dict[str, Any]],
    awaited: dict[str, int],
    view: dict[int, int],
    *,
    lost_too: bool = False,
) -> dict[int, dict[str, Any]]:
    """What the log ``events`` has as the answers that are ``awaited``, by their place.

    ``lost_too``: a job without an end was lost, and its answer says so.
    """
    found: dict[str, dict[str, dict]] = {}
    for event in as_function_calls(events) if awaited else ():
        if event.get("type") in ("tool_call", "tool_result") and not is_repeated(event):
            if (job := job_of(event)) in awaited:
                found.setdefault(job, {})[event["type"]] = event
    answers = {}
    for job, rows in found.items():
        if "tool_call" not in rows or not (lost_too or "tool_result" in rows):
            continue
        messages = replay_with_settled_tools(
            list(rows.values()), branch_view=view, include_metadata=True, resumable=True
        )
        answers |= {awaited[job]: one for one in messages if one["role"] == "tool"}
    return answers
