"""Cross-check every digest-backed read in the suite against the whole event log."""

import os
from copy import deepcopy
from inspect import unwrap

from kohakuterrarium.core.agent.history import beside
from kohakuterrarium.core.compact import branch as compact_branch
from kohakuterrarium.session.conversation import message_history
from kohakuterrarium.session.conversation.continuation import load_persisted_branch_view
from kohakuterrarium.session.history.prefix_window import StandInNeededError
from kohakuterrarium.session.history.replay import (
    index_parent_paths,
    resolve_selected_branches,
)
from kohakuterrarium.session.resume import window as window_module
from kohakuterrarium.session.resume.branch import prepare_saved_snapshot
from kohakuterrarium.session.store.records.conversation.snapshot import load_records

_real = window_module.read_resume_window
_real_compact = compact_branch._indexed_compact_inputs
_real_turn_content = message_history._indexed_turn_content
_real_beside = beside.prepare_beside
FAILURES: list[str] = []


def _log(line: str) -> None:
    path = os.environ.get("KT_RESUME_SHADOW_LOG")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")


def shadowed_read_resume_window(
    store, namespace, *, replay, needs_replay, records=None
):
    """Run the windowed read, then fail the test if the whole log disagrees."""
    window = _real(
        store, namespace, replay=replay, needs_replay=needs_replay, records=records
    )
    try:
        # Read below ``get_events`` so scan-budget tests do not count this pass.
        events = list(store._iter_events(namespace))
        digest_of = getattr(store, "event_digest", None)
        if callable(digest_of):
            digest = digest_of(namespace)
            view = load_persisted_branch_view(store, namespace)
            if digest.regular:
                expected = resolve_selected_branches(
                    events, index_parent_paths(events), view
                )
                if digest.select(view) != expected:
                    FAILURES.append(f"{namespace}: digest selection differs")
        if window is None:
            _log(f"full {namespace} events={len(events)}")
            return window
        _log(f"window {namespace} events={len(events)} skipped={window.skipped}")
        full = prepare_saved_snapshot(store, namespace, events)
        if full != window.prepared:
            _log(f"DIFF full={full!r}")
            _log(f"DIFF window={window.prepared!r}")
            FAILURES.append(f"{namespace}: windowed checkpoint differs from whole log")
    except Exception as exc:  # noqa: BLE001 - reported through FAILURES
        FAILURES.append(f"{namespace}: shadow check raised {exc!r}")
    return window


def shadowed_compact_inputs(store, agent_name, path, messages, keep_count):
    """Read compaction inputs from the digest, then fail if the whole log disagrees."""
    indexed = _real_compact(store, agent_name, path, messages, keep_count)
    if indexed is None:
        return None
    try:
        events = list(store._iter_events(agent_name))
        replaced = (
            compact_branch.compute_replaced_range(events, keep_count, path)
            if events
            else None
        )
        origins = compact_branch.job_origin_pairs(events)
        whole = (
            replaced,
            compact_branch.summary_source_path(messages, origins=origins),
            compact_branch.summary_result_event_ids(messages, events),
        )
        mine = (
            indexed.replaced,
            compact_branch.summary_source_path(messages, origins=indexed.origins),
            indexed.result_event_ids,
        )
        _log(f"compact {agent_name} events={len(events)} replaced={replaced}")
        if whole != mine:
            _log(f"DIFF compact whole={whole!r} indexed={mine!r}")
            FAILURES.append(f"{agent_name}: compaction inputs differ from whole log")
    except Exception as exc:  # noqa: BLE001 - reported through FAILURES
        FAILURES.append(f"{agent_name}: compact shadow check raised {exc!r}")
    return indexed


def shadowed_turn_content(store, agent_name, turn_index, branch_view):
    """Read a turn's user content from the digest, then check the whole log agrees."""
    try:
        indexed = _real_turn_content(store, agent_name, turn_index, branch_view)
    except Exception as raised:  # noqa: BLE001 - compared with the whole-log outcome
        indexed = repr(raised)
        failure = raised
    else:
        failure = None
    if indexed is message_history._UNANSWERED:
        return indexed
    try:
        events = list(store._iter_events(agent_name))
        try:
            branch = message_history.resolve_branch_view_strict(
                events, branch_view
            ).get(turn_index)
            whole = next(
                (
                    event.get("content")
                    for event in events
                    if event.get("type") == "user_message"
                    and event.get("turn_index") == turn_index
                    and event.get("branch_id") == branch
                ),
                None,
            )
        except Exception as raised:  # noqa: BLE001 - the same error must come out
            whole = repr(raised)
        _log(f"content {agent_name} events={len(events)}")
        if whole != indexed:
            FAILURES.append(f"{agent_name}: turn content differs from whole log")
    except Exception as exc:  # noqa: BLE001 - reported through FAILURES
        FAILURES.append(f"{agent_name}: turn content shadow raised {exc!r}")
    if failure is not None:
        raise failure
    return indexed


def _outcome(prepare, *args, **kwargs):
    """What a preparation gives, in a form that two of them can be compared by."""
    try:
        source = prepare(*args, **kwargs)
    except StandInNeededError:
        raise
    except Exception as raised:  # noqa: BLE001 - the same error must come out
        return repr(raised)
    if source is None:
        return None
    return (
        source.conversation.to_messages(include_metadata=True),
        source.view,
        source.cutoff,
        source.compact_state,
    )


async def shadowed_prepare_beside(agent, captured, prepare, /, *args, **kwargs):
    """Prepare from the part of the log, then fail if the whole log disagrees."""
    window = kwargs.get("window")
    if window is None:
        return await _real_beside(agent, captured, prepare, *args, **kwargs)
    given = {k: v for k, v in kwargs.items() if k != "window"}
    store, name = agent.session_store, agent.config.name

    def compared():
        part = window()
        if part is None:
            _log(f"prefix full {name}")
            return None
        events = list(store._iter_events(name))
        given["records"] = load_records(store, name)
        try:
            mine = _outcome(
                unwrap(prepare), agent, *args, events=part, **deepcopy(given)
            )
        except StandInNeededError:
            _log(f"prefix refused {name}")
            return part
        whole = _outcome(
            unwrap(prepare), agent, *args, events=events, **deepcopy(given)
        )
        _log(f"prefix {name} events={len(events)} read={len(part)}")
        if mine != whole:
            _log(f"DIFF prefix whole={whole!r}")
            _log(f"DIFF prefix window={mine!r}")
            FAILURES.append(f"{name}: windowed prefix differs from whole log")
        return part

    return await _real_beside(
        agent, captured, prepare, *args, **{**kwargs, "window": compared}
    )
