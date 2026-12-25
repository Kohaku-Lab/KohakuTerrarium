"""The part of a creature's history that ktui draws: some turns of the branches shown.

:func:`part_of` cuts it from a whole history, :func:`read_part` reads only its events
from the creature's session.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from typing import Any

from kohakuterrarium.builtins.ktui.absence import absence_of
from kohakuterrarium.builtins.ktui.spent import CHILD_KINDS
from kohakuterrarium.core.compact.shown import COMPACTION_ENDS
from kohakuterrarium.core.conversation.continuation import selected_branch_view
from kohakuterrarium.session.file_note import (
    ANSWERING,
    AWAY,
    FILE_NOTE,
    is_over,
    notes_at_their_turn,
)
from kohakuterrarium.session.history.replay import (
    collect_branch_metadata,
    dedupe_adjacent_duplicate_events,
    index_parent_paths,
    normalize_resumable_events,
    select_live_event_ids,
)
from kohakuterrarium.session.history.selection import SelectionCompatibility
from kohakuterrarium.session.store.events.digest import (
    CALL_TYPES,
    JOINED_TYPE,
    RESULT_TYPES,
    STUB_FLAG,
    STUB_TYPE,
)
from kohakuterrarium.session.store.events.lineage import ROOT
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

USER_KINDS = ("user_input", JOINED_TYPE)
# what the user and others said in a turn
SPOKEN_KINDS = (
    *USER_KINDS,
    "inbound_message",
    "trigger_fired",
    "activity:wire_inbound",
    "activity:page_message",
)
SAID_KINDS = (*SPOKEN_KINDS, "text", "text_chunk")
# a resumed (or redrawn) history shows its last turns; the older ones load on demand
RESUME_TURNS = 40
# more turns than a history has
ALL_TURNS = 1_000_000
# Events of other branches that are read along rather than read around.
_GAP = 64
# Turns before the part that are searched for how full the context was.
_CONTEXT_TURNS = 8

Branches = dict[int, int] | None
Until = tuple[int, bool] | None


@dataclass
class Part:
    """Events to draw in their order, and what is known of those before them."""

    events: list[dict]
    # turns of the user before them, and the event the part begins with if there are any
    older: int = 0
    begins: int | None = None
    # turn → (version shown, versions) of the turns with several branches
    versions: dict[int, tuple[int, int]] = field(default_factory=dict)
    # earlier events that count for the figures only
    counted: list[dict] = field(default_factory=list)
    # calls whose results come after the part
    later: set[str] = field(default_factory=set)
    # the history goes on before the events that were at hand
    unread: bool = False
    # when the last event before them was recorded
    since: float | None = None

    @property
    def is_cut(self) -> bool:
        """Whether there are turns before it."""
        return bool(self.older) or self.unread


def shown_branches(agent: Any) -> dict[int, int]:
    """The version chosen per turn: a remote proxy's own copy, else the agent's."""
    remote = getattr(agent, "_branch_view", None)
    return dict(selected_branch_view(agent) if remote is None else remote)


def is_open(agent: Any) -> bool:
    """Whether the end of its history may still go on: a turn runs, or its machine is away
    and nobody knows."""
    return bool(getattr(agent, "processing", False)) or absence_of(agent) is not None


def in_background(agent: Any, jobs: dict[str, Any]) -> set[str]:
    """The calls that run on beside the turns: as the server said, else those of ``jobs``
    (what the view of a creature here lists)."""
    told = getattr(getattr(agent, "session_store", None), "background", None)
    if told is not None:
        return set(told)
    return {job_id for job_id, job in jobs.items() if job.background}


def part_of(
    events: list[dict],
    branches: Branches = None,
    *,
    until: Until = None,
    turns: int | None = None,
    before: int | None = None,
    unread: bool = False,
) -> Part:
    """The last ``turns`` of ``events`` on ``branches`` (the latest of every turn without).

    ``until`` = (turn, keep its messages) stops at that turn; ``before`` stops at the event
    with that id. ``unread``: the history has more before ``events``, which may begin
    within a turn.
    """
    events = dedupe_adjacent_duplicate_events(events)
    finished = {_job(e) for e in events if e.get("type") in RESULT_TYPES}
    live = select_live_event_ids(events, branch_view=branches)
    versions = _numbered(_branches(events, branches), branches)
    events = [
        e
        for e in events
        if not (isinstance(e.get("event_id"), int) and e["event_id"] not in live)
    ]
    events = notes_at_their_turn(events, branches)
    if until is not None:
        events = _up_to(events, *until)
    if before is not None:
        ids = [event.get("event_id") for event in events]
        events = events[: ids.index(before) if before in ids else 0]
    starts = [i for i, e in enumerate(events) if e.get("type") in USER_KINDS]
    older = 0 if turns is None else max(0, len(starts) - turns)
    if not starts or not (older or unread):
        part = Part(events, versions=versions)
    else:
        cut = starts[older]
        begins = events[cut].get("event_id")
        counted = [e for e in events[:cut] if e.get("type") in _COUNTED]
        since = events[cut - 1].get("ts") if cut else None
        part = Part(events[cut:], older, begins, versions, counted, since=since)
    part.unread = unread
    if before is not None:
        part.later = _later(part.events, finished)
    return part


def turns_in(events: list[dict], branches: Branches) -> int:
    """How many turns of the user ``events`` show on ``branches``."""
    live = select_live_event_ids(events, branch_view=branches)
    said = (e for e in events if e.get("type") in USER_KINDS)
    return sum(e.get("event_id") in live for e in said)


_COUNTED = CHILD_KINDS | set(COMPACTION_ENDS) | {"token_usage", "session_info"}


def read_part(
    store: Any,
    name: str,
    branches: Branches = None,
    *,
    until: Until = None,
    turns: int | None = None,
    before: int | None = None,
    resumed: bool = False,
) -> Part | None:
    """What :func:`part_of` gives for the log of ``name``, read through its index.

    None when the index cannot tell. Of the earlier events only the last request counts,
    and what sub-agents used if the session is ``resumed``; calls without a result were
    interrupted then.
    """
    outline = _Outline.of(store, name, branches)
    if outline is None:
        return None
    starts = [
        start
        for start in outline.starts
        if until is None or start[2] < until[0] + bool(until[1])
    ]
    stop = end_turn = None
    if before is not None:
        end = next((i for i, start in enumerate(starts) if start[1] == before), None)
        if end is None:
            return None
        stop, _, end_turn = starts[end]
        starts = starts[:end]
    older = max(0, len(starts) - turns) if turns is not None else 0
    cut, begins, first_turn = starts[older] if older else (0, None, None)

    def in_part(note: dict) -> bool:
        turn = note["turn"]
        after = first_turn is None or turn > first_turn
        return after and (end_turn is None or turn <= end_turn)

    rows = outline.read(cut, outline.seq if stop is None else stop, until)
    events = [rows[seq] for seq in sorted(rows)]
    events = [e for e in events if not is_over(e, store.unsaved_since)]
    events = outline.shown(dedupe_adjacent_duplicate_events(events))
    events = [e for e in events if not _is_note(e, AWAY)]
    events += [e for e in outline.notes() if _is_note(e, AWAY) and in_part(e)]
    events = notes_at_their_turn(events, branches)
    if until is not None:
        events = _up_to(events, *until)
    if before is not None:
        events = [e for e in events if not _is_note(e, ANSWERING)]
    events = [e for e in events if not e.get(STUB_FLAG)]

    counted = outline.children(begins) if resumed and older else []
    if older and not any(e.get("type") == "token_usage" for e in events):
        counted += outline.last_request(cut)
    if resumed:
        ended = normalize_resumable_events(
            [
                e
                for e in events
                if e.get("type") in CALL_TYPES and _job(e) not in outline.finished
            ]
        )
        events += [e for e in ended if e.get("_synthetic_resume")]
    later = set() if before is None else _later(events, outline.finished)
    versions = _numbered(outline.branches, branches)
    since = outline.last_at(cut) if older else None
    return Part(events, older, begins, versions, counted, later, since=since)


def versions_at(agent: Any, turn: int) -> tuple[list[int], int]:
    """The branches of ``turn`` beside the shown one, and the shown one."""
    branches = shown_branches(agent)
    store = agent.session_store
    outline = _asked(store, partial(_Outline.of, store, agent.config.name, branches))
    known = outline and outline.branches
    known = _branches(whole_history(agent), branches) if known is None else known
    found = sorted(known.get(turn, ()))
    return found, branches.get(turn, max(found, default=0))


def current_part(agent: Any, **which: Any) -> Part:
    """The part of ``agent``'s history on the branches shown, read as little as possible."""
    store, branches = agent.session_store, shown_branches(agent)
    part = _asked(
        store, partial(read_part, store, agent.config.name, branches, **which)
    )
    if part is None:
        unread = getattr(store, "unread", False)
        part = part_of(whole_history(agent), branches, unread=unread, **which)
    return part


async def part_beside(agent: Any, **which: Any) -> Part:
    """:func:`current_part`, read on the session's own thread where it has one."""
    run = getattr(agent.session_store, "run", None)
    if run is None:
        return current_part(agent, **which)
    return await run(partial(current_part, agent, **which))


async def saved_part(agent: Any) -> Part | None:
    """The last turns of a resumed ``agent`` whose history waits for a front end."""
    if not agent._resume_events_wait:
        return None
    if agent.session_store is None:
        return _take_saved(agent)
    return await agent.session_store.run(_take_saved, agent)


def _take_saved(agent: Any) -> Part:
    store, branches = agent.session_store, shown_branches(agent)
    part = _asked(
        store,
        partial(
            read_part,
            store,
            agent.config.name,
            branches,
            turns=RESUME_TURNS,
            resumed=True,
        ),
    )
    if part is None:
        events = agent._pending_resume_events or []
        part = part_of(events, branches, turns=RESUME_TURNS)
    agent._pending_resume_events = None
    return part


def whole_history(agent: Any) -> list[dict]:
    """Every event recorded for ``agent``; none when they cannot be read."""
    store = getattr(agent, "session_store", None)
    if store is None:
        return []
    try:
        return list(store.get_events(agent.config.name))
    except Exception as exc:
        logger.warning("ktui could not read the history", error=str(exc))
        return []


def _asked(store: Any, read: Callable[[], Any]) -> Any:
    """What ``read`` gives; None when the session has no index or it fails."""
    if not callable(getattr(store, "event_digest", None)):
        return None
    try:
        return read()
    except Exception as exc:
        logger.warning("ktui reads the whole history", error=str(exc), exc_info=True)
        return None


class _Outline:
    """The turns and branches of a log, known without reading its events."""

    @classmethod
    def of(cls, store: Any, name: str, branches: Branches) -> "_Outline | None":
        digest = store.event_digest(name)
        with store.digest_lock:
            if not (digest.regular and digest.complete):
                return None
            if any(kind in USER_KINDS for _, kind in digest.loose):
                return None
            return cls(store, name, branches, digest)

    def __init__(self, store: Any, name: str, branches: Branches, digest: Any) -> None:
        self.store, self.name = store, name
        self.seq = digest.seq
        self.loose = [tuple(row) for row in digest.loose]
        self.finished = {job for _, is_result, job, *_ in digest.jobs if is_result}
        selected = digest.select(branches)
        self.lineage = SelectionCompatibility(selected)
        leaves = digest.leaving_turns(selected)
        # turn → its branches that go on from the turns shown before it
        self.branches: dict[int, set[int]] = {}
        # stand-ins, by sequence, for the start of each turn shown and what was said in it
        self.rows: dict[int, dict] = {}
        # (sequence, event id, turn) of each message of the user that is shown
        self.starts: list[tuple[int, int, int]] = []
        known = [
            (entry[0], entry[1], STUB_TYPE, *pair, entry[2])
            for pair, entry in digest.pairs.items()
        ]
        known += [tuple(row) for row in digest.users]
        known += [
            (seq, eid, JOINED_TYPE, turn, branch, node)
            for seq, eid, turn, branch, node in digest.joined
        ]
        for seq, eid, kind, turn, branch, node in known:
            if node != ROOT and leaves[node] < turn:
                continue
            self.branches.setdefault(turn, set()).add(branch)
            if selected.get(turn) != branch:
                continue
            self.rows[seq] = {
                "type": kind,
                "event_id": eid,
                "turn_index": turn,
                "branch_id": branch,
                STUB_FLAG: True,
            }
            if kind in USER_KINDS:
                self.starts.append((seq, eid, turn))
        self.starts.sort()
        self.pairs = {(e["turn_index"], e["branch_id"]) for e in self.rows.values()}
        self.spans = {
            pair: (entry[3], entry[4] + 1)
            for pair, entry in digest.pairs.items()
            if pair in self.pairs
        }

    def shown(self, events: list[dict]) -> list[dict]:
        """Those of ``events`` that are on the branches shown, or on none."""
        paths = index_parent_paths(events)

        def shows(event: dict) -> bool:
            turn, branch = event.get("turn_index"), event.get("branch_id")
            if not isinstance(turn, int) or not isinstance(branch, int):
                return True
            if (turn, branch) not in self.pairs:
                return False
            path = event.get("parent_branch_path") and paths.get(event["event_id"])
            return not path or self.lineage.matches(path, turn)

        return [event for event in events if shows(event)]

    def read(self, start: int, stop: int, until: Until) -> dict[int, dict]:
        """The events shown from ``start`` to ``stop`` by sequence; stand-ins for others."""
        spans: list[list[int]] = []
        for low, high in sorted(
            span
            for (turn, _), span in self.spans.items()
            if until is None or turn <= until[0]
        ):
            low, high = max(low, start), min(high, stop)
            if low >= high:
                continue
            if spans and low <= spans[-1][1] + _GAP:
                spans[-1][1] = max(spans[-1][1], high)
            else:
                spans.append([low, high])
        rows = {seq: row for seq, row in self.rows.items() if start <= seq < stop}
        apart = [seq for seq, _ in self.loose if start <= seq < stop]
        rows |= self.store.get_events_at_seqs(self.name, apart)
        for low, high in spans:
            rows |= self.store.get_events_with_seqs(self.name, low, high)
        return rows

    def notes(self) -> list[dict]:
        """Every note about the file of the session, in order."""
        seqs = [seq for seq, kind in self.loose if kind == FILE_NOTE]
        found = self.store.get_events_at_seqs(self.name, seqs)
        return [found[seq] for seq in sorted(found)]

    def children(self, begins: int | None) -> list[dict]:
        """What sub-agents reported before the event ``begins``."""
        reports = self.store.subagent_events(self.name)
        return self.shown([e for e in reports if e["event_id"] < begins])

    def last_at(self, cut: int) -> float | None:
        """When the last event shown before ``cut`` was recorded."""
        before = sorted(span for span in self.spans.values() if span[0] < cut)
        for low, high in reversed(before[-_CONTEXT_TURNS:]):
            high = min(high, cut)
            low = max(low, high - _GAP)
            rows = self.store.get_events_with_seqs(self.name, low, high)
            if shown := self.shown([rows[seq] for seq in sorted(rows)]):
                return shown[-1].get("ts")
        return None

    def last_request(self, cut: int) -> list[dict]:
        """The last request before ``cut``, if one is near."""
        before = sorted((span for span in self.spans.values() if span[0] < cut))
        for low, high in reversed(before[-_CONTEXT_TURNS:]):
            rows = self.store.get_events_with_seqs(self.name, low, min(high, cut))
            asked = [rows[s] for s in sorted(rows) if rows[s]["type"] == "token_usage"]
            if shown := self.shown(asked):
                return shown[-1:]
        return []


def _job(event: dict) -> str:
    return str(event.get("call_id") or event.get("job_id") or "")


def _later(events: list[dict], finished: set[str]) -> set[str]:
    """The calls among ``events`` that are ``finished`` by a result not among them."""
    calls = {_job(e) for e in events if e.get("type") in CALL_TYPES}
    here = {_job(e) for e in events if e.get("type") in RESULT_TYPES}
    return calls & (finished - here)


def _is_note(event: dict, kind: str) -> bool:
    return event.get("type") == FILE_NOTE and event.get("kind") == kind


def _up_to(events: list[dict], last: int, keep_messages: bool) -> list[dict]:
    """The events before turn ``last``, with what was said in it when ``keep_messages``."""
    kept = []
    for event in events:
        turn = event.get("turn_index")
        if isinstance(turn, int) and turn >= last:
            if turn > last or not keep_messages:
                break
            if event.get("type") not in SPOKEN_KINDS:
                continue
        kept.append(event)
    return kept


def _branches(events: list[dict], branches: Branches) -> dict[int, set[int]]:
    """turn → its branches that go on from the turns shown before it."""
    known = collect_branch_metadata(events, branch_view=branches)
    return {turn: set(info["branches"]) for turn, info in known.items()}


def _numbered(
    known: dict[int, set[int]], branches: Branches
) -> dict[int, tuple[int, int]]:
    """turn → (version shown, versions) for the turns with several branches."""
    out: dict[int, tuple[int, int]] = {}
    for turn, found in known.items():
        if len(found) < 2:
            continue
        shown = (branches or {}).get(turn, max(found))
        index = sorted(found).index(shown) + 1 if shown in found else len(found)
        out[turn] = (index, len(found))
    return out
