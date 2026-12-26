"""Rows for the conversations of a file that has none.

The branch that goes on gets one for the beginning of each of its turns, as if they had
been written while it was worked on: what the model had then, with the summary of that
time. Another branch gets one when it was saved, else its rows are made when somebody
goes there.
"""

from collections import deque
from collections.abc import Iterator
from itertools import pairwise
from typing import Any

from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.session.conversation.chosen import load_persisted_branch_view
from kohakuterrarium.session.conversation.line import SavedLines, keep_line
from kohakuterrarium.session.conversation.replayed import replayed_compact_state
from kohakuterrarium.session.history.replay import (
    index_parent_paths,
    select_live_event_ids,
)
from kohakuterrarium.session.history.settled import (
    replay_with_settled_tools,
    snapshot_needs_settled_tool_replay,
)
from kohakuterrarium.session.conversation.older.checkpoint import (
    is_whole,
    prepare_snapshot,
)
from kohakuterrarium.session.conversation.older.last import last_conversation
from kohakuterrarium.session.store.events.digest import COMPACT_TYPES, REWOUND_EVENT
from kohakuterrarium.session.store.records.conversation.lines import (
    HeldLines,
    LineLostError,
    Lines,
    SavedLine,
    known_until,
)
from kohakuterrarium.session.store.records.conversation.snapshot import load_records
from kohakuterrarium.utils.progress import work_done, work_part

logger = get_logger(__name__)

View = dict[int, int]
# After these the conversation has no longer what was said before.
_BREAKS = frozenset({*COMPACT_TYPES, "context_cleared"})
_NO_ROW: tuple[int, list[dict], int] = 0, [], 0


def lines_of(store: Any, name: str, events: list[dict] | None = None) -> Lines:
    """The rows of ``name``; for a file without them, some that are in no file.

    ``events`` is the log, for who has read it.
    """
    if store.lines.last(name):
        return store.lines
    events = store.get_events(name) if events is None else events
    lines, records = HeldLines(), load_records(store, name)
    if (now := last_conversation(store, name, events, records)) is not None:
        _write(name, events, now, records, lines)
    return lines


def lines_from_log(store: Any, name: str, events: list[dict], view: View) -> Lines:
    """Rows of the branch ``view`` alone as the log tells it, in no file."""
    lines, view = HeldLines(), _turns_of(view)
    writer = _Writer(lines, name, events)
    writer.earlier(view)
    writer.turns(_at_its_end(store, name, events, view), view)
    return lines


def carry_rows(source: Any, dest: Any, agent: str, through: int) -> None:
    """Copy the rows of ``agent`` into the empty ``dest`` that know of no event after
    ``through``."""
    lines = lines_of(source, agent)
    for number, row in reversed(list(lines.heads(agent))):
        if isinstance(row, dict) and known_until(row) <= through:
            dest.lines.copy(agent, number, row)


def newest_through(
    store: Any, agent: str, through: int, view: View
) -> dict[str, Any] | None:
    """The conversation of ``agent`` in ``view`` as it had it at the event ``through``."""
    events = [e for e in store.get_events(agent) if e["event_id"] <= through]
    begun = {(event.get("turn_index"), event.get("branch_id")) for event in events}
    then = {turn: branch for turn, branch in view.items() if (turn, branch) in begun}
    for lines in (lines_of(store, agent), None):
        lines = lines or lines_from_log(store, agent, events, then)
        for number, row in lines.heads(agent):
            if (
                isinstance(row, dict)
                and known_until(row) <= through
                and dict(row["path"]) == then
                and (line := _read(lines, agent, number)) is not None
            ):
                return {**row, "messages": line.messages}
    return None


def _read(lines: Lines, agent: str, number: int) -> SavedLine | None:
    try:
        return lines.read(agent, number)
    except LineLostError as error:
        logger.warning("Conversation read from the log", error=str(error))
        return None


def line_before_rows(store: Any, name: str, events: list[dict]) -> dict | None:
    """The conversation that ``name`` goes on with, as :meth:`SavedLines.newest` gives it.

    A store that may write has its rows then, so this is needed once. None when nothing
    was said.
    """
    records = load_records(store, name)
    work_done(1, 10)
    with work_part(0.1, 0.3):
        now = last_conversation(store, name, events, records)
    if now is None or store.read_only:
        return now
    with work_part(0.3, 1), store.as_one():
        _write(name, events, now, records, store.lines)
    logger.info("Conversation has its rows", agent=name, rows=store.lines.last(name))
    chosen = load_persisted_branch_view(store, name)
    return SavedLines(store, name, events).newest(chosen) or now


def _turns_of(view: View) -> View:
    return {turn: b for turn, b in sorted(view.items()) if turn > 0 and b > 0}


def _write(
    name: str,
    events: list[dict],
    now: dict[str, Any],
    records: list[dict],
    lines: Lines,
) -> None:
    """Rows for the branch that ``now`` is on, and one for each other that was saved.

    What of another branch was not saved is read from the log when somebody goes there.
    """
    writer, current = _Writer(lines, name, events), _turns_of(now["selected"])
    with work_part(0, 0.5):
        writer.earlier(current)
    writer.turns(now, current)
    left = [
        record
        for record in records
        if not dict(record["path"]).items() <= current.items()
    ]
    if left:
        with work_part(0.5, 1):
            for record in _whole_ones(left, events):
                writer.left(record)
        writer.again(current)


def _whole_ones(records: list[dict], events: list[dict]) -> Iterator[dict]:
    """The newest of the ``records`` of each branch, when it holds all of its branch."""
    paths = index_parent_paths(events)
    ancestry: dict[Any, tuple] = {}
    of_turn: dict[Any, list[dict]] = {}
    asked: dict[Any, list[dict]] = {}
    for event in events:
        pair = event.get("turn_index"), event.get("branch_id")
        ancestry.setdefault(pair, paths.get(event["event_id"], ()))
        of_turn.setdefault(pair, []).append(event)
        if event.get("type") in ("user_message", REWOUND_EVENT):
            asked.setdefault(pair, []).append(event)
    newest = {
        tuple(map(tuple, record["path"])): record
        for record in sorted(records, key=lambda one: one["watermark"])
    }
    for done, (path, record) in enumerate(newest.items()):
        work_done(done, len(newest))
        *before, last = path or [None]
        if last is None or ancestry.get(last) != tuple(before):
            continue
        questions = [event for pair in before for event in asked.get(pair, ())]
        if is_whole(record, [*questions, *of_turn[last]]):
            yield record


def _at_its_end(
    store: Any, name: str, events: list[dict], view: dict[int, int]
) -> dict[str, Any]:
    prepared = prepare_snapshot(
        store,
        name,
        events,
        view,
        replay=replay_with_settled_tools,
        needs_replay=snapshot_needs_settled_tool_replay,
    )
    if prepared is not None:
        return prepared
    messages = replay_with_settled_tools(
        events, branch_view=view, include_metadata=True
    )
    return {"messages": messages}


class _Writer:
    """Writes the rows of one creature; a turn that branches share has its rows once."""

    def __init__(self, lines: Lines, name: str, events: list[dict]) -> None:
        self._lines, self._name, self._events = lines, name, events
        self._latest = max((event["event_id"] for event in events), default=0)
        self._first: dict[tuple[int, int], int] = {}
        for event in events:
            pair = event.get("turn_index"), event.get("branch_id")
            self._first.setdefault(pair, event["event_id"])
        self._breaks = [
            event["event_id"] for event in events if event.get("type") in _BREAKS
        ]
        # By break and path: the row, its messages and its ``after``.
        self._written: dict[tuple, tuple[int, list[dict], int]] = {}
        self._last: tuple[int, list[dict], int] = _NO_ROW
        self._current: tuple[dict[str, Any], int] = {}, 0
        # The rows of the branches that were left last.
        self._left: deque[tuple[int, list[dict], int]] = deque(maxlen=8)

    def _told(self, view: View) -> list[int]:
        """The summaries and clears on the branch ``view``, by their events."""
        if not self._breaks:
            return []
        live = select_live_event_ids(self._events, branch_view=view)
        return [one for one in self._breaks if one in live]

    def earlier(self, view: View) -> None:
        """What was said on the branch before each of its summaries and clears."""
        told = [0, *self._told(view)]
        for at, (since, until) in enumerate(pairwise(told), 1):
            said = [event for event in self._events if event["event_id"] < until]
            with work_part((at - 1) / len(told), at / len(told)):
                messages = replay_with_settled_tools(
                    said, branch_view=view, include_metadata=True
                )
            path = {t: b for t, b in view.items() if self._first[t, b] < until}
            found = {"messages": messages, "after": until - 1}
            self.turns(found, path, since)

    def turns(
        self, found: dict[str, Any], view: View, since: int | None = None
    ) -> None:
        """A row for the beginning of each turn that ``found`` holds, and one for its end."""
        if since is None:
            since = max(self._told(view), default=0)
        messages, turn = found["messages"], 0
        for at, message in enumerate(messages):
            opens = (message.get("metadata") or {}).get("turn_index")
            if message.get("role") != "user" or type(opens) is not int or opens <= turn:
                continue
            if turn and opens in view:
                path = {t: b for t, b in view.items() if t < opens}
                after = max(since, self._first[opens, view[opens]] - 1)
                self._row(found, messages[:at], path, since, after)
            turn = opens
        after = found.get("after", self._latest)
        self._row(found, messages, view, since, after, is_end=True)
        self._current = found, since

    def left(self, record: dict[str, Any]) -> None:
        """One row for a branch that was left, with what was saved of it."""
        messages, after = record["messages"], record["watermark"]
        # Saved one after the other, they mostly begin alike.
        self._last = max(
            (row for row in self._left if row[2] <= after),
            key=lambda row: _alike(row[1], messages),
            default=_NO_ROW,
        )
        self._row(record, messages, dict(record["path"]), 0, after, is_end=True)
        self._left.append(self._last)

    def again(self, view: View) -> None:
        """The conversation of the branch ``view`` as the newest row again."""
        found, since = self._current
        self._last = self._written[since, tuple(sorted(view.items()))]
        self._row(found, found["messages"], view, since, self._latest, is_end=True)

    def _row(
        self,
        found: dict[str, Any],
        messages: list[dict],
        path: View,
        since: int,
        after: int,
        *,
        is_end: bool = False,
    ) -> None:
        key = since, tuple(sorted(path.items()))
        if key in self._written and not is_end:
            self._last = self._written[key]
            return
        # A row goes on from one that knows of no later event, so a cut keeps both.
        number, before, _ = self._last if self._last[2] <= after else _NO_ROW
        cutoff = found.get("context_cutoff_event_id", 0)
        state = found.get("compact_state") or replayed_compact_state(messages)
        saved = {
            "selected": path,
            "compact_state": state,
            "context_cutoff_event_id": cutoff if cutoff <= after else 0,
            "messages": before,
            "origin": (number, len(before)),
        }
        number = keep_line(self._lines, self._name, saved, messages, after=after)
        self._last = self._written[key] = number, messages, after


def _alike(messages: list[dict], other: list[dict]) -> int:
    """With how many equal messages both begin."""
    pairs = enumerate(zip(messages, other))
    return next((at for at, (a, b) in pairs if a != b), min(len(messages), len(other)))


__all__ = [
    "carry_rows",
    "line_before_rows",
    "lines_from_log",
    "lines_of",
    "newest_through",
]
