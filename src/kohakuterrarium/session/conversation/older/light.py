"""The log of a creature without the long texts that its last conversation leaves out.

A long session was mostly said before the last summary, or on another branch. Of that only
the order of its events counts, so a text there is not kept in memory.
"""

from collections.abc import Collection, Iterator
from typing import Any

from kohakuterrarium.session.conversation.chosen import load_persisted_branch_view
from kohakuterrarium.session.history.replay import (
    compact_covered_event_ids,
    index_parent_paths,
    select_live_event_ids,
)
from kohakuterrarium.session.store.events.digest import RESULT_TYPES, job_of
from kohakuterrarium.session.store.events.light import light_event
from kohakuterrarium.session.store.events.paths import share_branch_paths
from kohakuterrarium.utils.progress import work_done

# So many events are read again at once, and lie between two reports of progress.
_BATCH, _COUNTED_AT = 256, 4096


def read_light(
    store: Any, name: str, places: Collection[tuple[int, int]]
) -> tuple[list[dict[str, Any]], bool]:
    """The log of ``name``, and whether a text is left out.

    Whole is what the chosen branch has since its last summary or clear, and the turns
    ``places``.
    """
    seqs: list[int] = []
    total = store.event_sequence(name)

    def rows() -> Iterator[dict[str, Any]]:
        for seq, event in store.iter_events(name, 0):
            seqs.append(seq)
            if not len(seqs) % _COUNTED_AT:
                work_done(len(seqs), total)
            yield event

    events, left_out = [], set()
    for at, event in enumerate(share_branch_paths(rows())):
        events.append(light_event(event))
        if events[-1] is not event:
            left_out.add(at)
    needed = _needed(events, load_persisted_branch_view(store, name), places)
    # One stored twice in a row is told by its neighbour.
    beside = {at + step for at in needed for step in (-1, 0, 1)}
    again = {seqs[at]: at for at in beside & left_out}
    wanted = sorted(again)
    for start in range(0, len(wanted), _BATCH):
        batch = wanted[start : start + _BATCH]
        for seq, event in store.get_events_at_seqs(name, batch).items():
            at = again[seq]
            if "parent_branch_path" in event:
                event["parent_branch_path"] = events[at]["parent_branch_path"]
            events[at] = event
            left_out.discard(at)
    return events, bool(left_out)


def _needed(
    events: list[dict[str, Any]],
    chosen: dict[int, int] | None,
    places: Collection[tuple[int, int]],
) -> set[int]:
    """Where the events are whose texts the last conversation has."""
    paths = index_parent_paths(events)
    live = select_live_event_ids(events, branch_view=chosen, parent_paths=paths)
    live -= compact_covered_event_ids(events, chosen, parent_paths=paths)
    cleared = max(
        (
            event["event_id"]
            for event in events
            if event.get("type") == "context_cleared" and event["event_id"] in live
        ),
        default=0,
    )
    needed = {
        at
        for at, event in enumerate(events)
        if (event.get("event_id") in live and event["event_id"] > cleared)
        or (event.get("turn_index"), event.get("branch_id")) in places
    }
    jobs = {job_of(events[at]) for at in needed} - {""}
    # The end of a job may stand on another branch than its call.
    return needed | {
        at
        for at, event in enumerate(events)
        if event.get("type") in RESULT_TYPES and job_of(event) in jobs
    }


__all__ = ["read_light"]
