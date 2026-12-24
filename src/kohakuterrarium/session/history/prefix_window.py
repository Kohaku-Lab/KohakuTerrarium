"""Read only the part of an event log that the history before one message needs.

What a compaction summary of the same branch replaced, and what other branches
hold, is stood in for by payload-free records of the store's event digest.
"""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.core.compact.branch import CompactRule, compact_rule_from_event
from kohakuterrarium.session.history.branch_paths import index_parent_paths
from kohakuterrarium.session.history.raw import (
    UserMessageSelector,
    select_raw_history_prefix,
)
from kohakuterrarium.session.history.replay import (
    compact_replacement_rules,
    select_live_event_ids,
)
from kohakuterrarium.session.store.events.digest import (
    RESULT_TYPES,
    STUB_FLAG,
    STUB_LAST,
)


class StandInNeededError(Exception):
    """The answer depends on an event that only a stand-in is there for."""


def check_stand_ins(events: list[dict], branch_view: dict[int, int] | None) -> None:
    """Refuse ``events`` when a stand-in in them is live and no summary replaces it."""
    stand_ins = [event for event in events if event.get(STUB_FLAG)]
    if not stand_ins:
        return
    paths = index_parent_paths(events)
    live = select_live_event_ids(events, branch_view=branch_view, parent_paths=paths)
    rules = compact_replacement_rules(events, branch_view, parent_paths=paths)
    for event in stand_ins:
        first, where = event["event_id"], (event["turn_index"], event["branch_id"])
        last = event.get(STUB_LAST, first)
        if first in live and not any(
            rule.covers(first, *where) and rule.covers(last, *where) for rule in rules
        ):
            raise StandInNeededError


def refuse_stand_ins(replay: Callable) -> Callable:
    """``replay`` that raises :class:`StandInNeededError` where it would miss an event."""

    def run(
        events: list[dict], *, branch_view: dict[int, int] | None = None, **kwargs: Any
    ) -> list[dict]:
        check_stand_ins(events, branch_view)
        return replay(events, branch_view=branch_view, **kwargs)

    return run


def _last_summary(
    rules: list[CompactRule], path: set[tuple[int, int]]
) -> CompactRule | None:
    """The summary that replaces most of ``path`` and depends on nothing else."""
    usable = [
        (len(inputs), order)
        for order, rule in enumerate(rules)
        if rule.path is not None
        and (inputs := rule.inputs()) is not None
        and inputs <= path
    ]
    return rules[max(usable)[1]] if usable else None


def read_prefix_window(
    store: Any,
    name: str,
    target: UserMessageSelector,
    branch_view: dict[int, int] | None = None,
) -> list[dict] | None:
    """``name``'s events for the history up to the end of ``target``'s turn.

    None says that only the whole log can answer. The events are for a replay
    under :func:`refuse_stand_ins`.
    """
    digest_of = getattr(store, "event_digest", None)
    if not callable(digest_of):
        return None
    digest = digest_of(name)
    with store.digest_lock:
        if not (digest.regular and digest.complete):
            return None
        summary_seqs = digest.summaries_below()
    said = store.user_message_events(name, target.turn_index, target.branch_id)
    if [event.get("event_id") for event in said] != [target.event_id]:
        return None
    view = select_raw_history_prefix(
        said, selector=target, branch_view=branch_view, copy=False
    ).branch_view
    path = {(t, b) for t, b in view.items() if t < target.turn_index}
    summaries = store.get_events_at_seqs(name, summary_seqs)
    rules = [
        rule
        for seq in sorted(summaries)
        if (rule := compact_rule_from_event(summaries[seq])) is not None
    ]
    rule = _last_summary(rules, path)
    with store.digest_lock:
        selected = digest.select(view)
        before = {(t, b) for t, b in selected.items() if 0 < t < target.turn_index}
        if before != path:
            return None
        latest = _last_summary(rules, set(selected.items()))
        floor, floor_id = digest.floor_mark(0 if rule is None else rule.replaced_to)
        if latest is not None and latest.replaced_to < floor_id:
            return None
        own = {*path, (target.turn_index, target.branch_id)}
        stop = 1 + max(entry[4] for pair, entry in digest.pairs.items() if pair in own)
        stand_ins = dict(digest.stubs(digest.seq, selected, below_id=floor_id))
        # What goes on behind the window is only stood in for.
        cut = [
            entry[0]
            for (turn, branch), entry in digest.pairs.items()
            if entry[0] < stop <= entry[4] and turn > 0 and branch > 0
        ]
    read = store.get_events_with_seqs(name, floor, stop)
    jobs = {
        str(event.get("call_id") or event.get("job_id") or "")
        for event in read.values()
        if event.get("type") in RESULT_TYPES
    }
    with store.digest_lock:
        replaced = set() if rule is None else rule.path
        standing, standing_jobs = digest.unreplaced_jobs(floor, replaced)
        late, late_jobs = digest.late_results(stop)
        calls, _ = digest.job_seqs((jobs | standing_jobs | late_jobs) - {""}, set())
        apart = [seq for seq, *_ in (*digest.loose, *digest.rewinds) if seq < stop]
    wanted = {*standing, *late, *calls, *apart, *summary_seqs} - read.keys()
    kept = store.get_events_at_seqs(name, sorted(wanted))
    found = {**stand_ins, **kept, **read, **{seq: stand_ins[seq] for seq in cut}}
    return [found[seq] for seq in sorted(found)]
