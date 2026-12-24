"""Read only the part of an agent's event log that a resume still depends on.

Events that the newest compaction summary replaced are stood in for by
payload-free records from the store's event digest, so the cost of a resume
follows the size of the live context, not the age of the session.
"""

from typing import Any, Callable, NamedTuple

from kohakuterrarium.core.compact.branch import compact_rule_from_event
from kohakuterrarium.core.conversation.continuation import load_persisted_branch_view
from kohakuterrarium.core.conversation.snapshot import prepare_snapshot
from kohakuterrarium.session.history.prefix_window import StandInNeededError
from kohakuterrarium.session.history.replay import REWOUND_EVENT, index_parent_paths
from kohakuterrarium.session.store.events.digest import (
    COMPACT_TYPES,
    RESULT_TYPES,
    STUB_FLAG,
)
from kohakuterrarium.session.store.records.snapshot import load_records
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class ResumeWindow(NamedTuple):
    """A prepared checkpoint and the recorded events its window read."""

    prepared: dict
    events: list[dict]
    selected: dict[int, int]
    skipped: int


def _guarded(replay: Callable) -> Callable:
    def run(events: list[dict], **kwargs: Any) -> list[dict]:
        if any(event.get(STUB_FLAG) for event in events):
            raise StandInNeededError
        return replay(events, **kwargs)

    return run


def _winning_summary(summaries: list[dict], selected: dict[int, int]) -> Any:
    """The summary rule replay would apply under ``selected``, if any applies."""
    pairs = set(selected.items())
    rules = [rule for event in summaries if (rule := compact_rule_from_event(event))]
    eligible = [rule for rule in rules if rule.priority(pairs)[0] > 0]
    if not eligible:
        return None
    return max(
        enumerate(eligible), key=lambda item: (*item[1].priority(pairs), item[0])
    )[1]


_RESULT_TYPES = frozenset(RESULT_TYPES)


def read_resume_window(
    store: Any,
    namespace: str,
    *,
    replay: Callable,
    needs_replay: Callable,
    records: list[dict] | None = None,
) -> ResumeWindow | None:
    """Prepare ``namespace``'s checkpoint from its digest and its unreplaced events.

    None means the window cannot answer (no digest support, an irregular log,
    nothing replaced yet, or no checkpoint on the selected lineage that the
    windowed events confirm) and the caller must read the whole log.
    ``records`` are the namespace's checkpoints, when already loaded.
    """
    digest_of = getattr(store, "event_digest", None)
    if not callable(digest_of):
        return None
    if records is None:
        records = load_records(store, namespace)
    if not records:
        return None
    digest = digest_of(namespace)
    with store.digest_lock:
        if not digest.regular:
            return None
        selected = digest.select(load_persisted_branch_view(store, namespace))
        summary_seqs = digest.summaries_below()
    records = [
        record
        for record in records
        if all(selected.get(turn) == branch for turn, branch in record["path"])
    ]
    summaries = store.get_events_at_seqs(namespace, summary_seqs)
    rule = _winning_summary([summaries[seq] for seq in sorted(summaries)], selected)
    if rule is not None:
        records = [r for r in records if r["watermark"] >= rule.replaced_to]
    cutoffs = [record.get("context_cutoff_event_id", 0) for record in records]
    if not records or (rule is None and not all(cutoffs)):
        return None
    bound = min(
        [c for c in cutoffs if c] + ([] if rule is None else [rule.replaced_to])
    )
    with store.digest_lock:
        floor = digest.seq_floor(bound)
    if floor <= 0:
        return None
    tail = store.get_events_from_seq(namespace, floor)
    tail_results = {
        str(event.get("call_id") or event.get("job_id") or "")
        for event in tail
        if event.get("type") in _RESULT_TYPES
    }
    with store.digest_lock:
        stubs = dict(digest.stubs(floor, selected))
        # A summary replaces only its own lineage; with none, nothing is replaced.
        replaced = set() if rule is None else rule.path
        standing, standing_results = digest.unreplaced_jobs(floor, replaced)
        calls = digest.calls_below(floor, (tail_results | standing_results) - {""})
        rewinds = [seq for (seq,) in digest.rewinds if seq < floor]
        wanted = {*standing, *calls, *digest.summaries_below(floor), *rewinds}
    kept = store.get_events_at_seqs(namespace, sorted(wanted))
    older = {**stubs, **kept}
    apart = {*COMPACT_TYPES, REWOUND_EVENT}
    real = [kept[seq] for seq in sorted(kept) if kept[seq].get("type") not in apart]
    events = [*(older[seq] for seq in sorted(older)), *tail]
    try:
        prepared = prepare_snapshot(
            store,
            namespace,
            events,
            selected,
            records=records,
            parent_paths=index_parent_paths(events),
            replay=_guarded(replay),
            needs_replay=needs_replay,
            keep_delivered_pending=True,
            replay_without_candidate=False,
        )
    except StandInNeededError:
        return None
    if prepared is None:
        return None
    return ResumeWindow(prepared, [*real, *tail], selected, floor)
