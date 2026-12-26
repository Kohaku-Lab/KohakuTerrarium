"""Rows for the conversations of a file that has none.

Every branch gets one for the beginning of each of its turns, as if they had been written
while it was worked on: what the model had then, with the summary of that time.
"""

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
from kohakuterrarium.session.conversation.older.checkpoint import prepare_snapshot
from kohakuterrarium.session.conversation.older.last import last_conversation
from kohakuterrarium.session.store.events.digest import COMPACT_TYPES
from kohakuterrarium.session.store.records.conversation.lines import (
    HeldLines,
    Lines,
    known_until,
)

logger = get_logger(__name__)

View = dict[int, int]
_NO_ROW: tuple[int, list[dict], int] = 0, [], 0


def lines_of(store: Any, name: str, events: list[dict] | None = None) -> Lines:
    """The rows of ``name``; for a file without them, some that are in no file.

    ``events`` is the log, for who has read it.
    """
    if store.lines.last(name):
        return store.lines
    return lines_from_log(store, name, events)


def lines_from_log(store: Any, name: str, events: list[dict] | None = None) -> Lines:
    """Rows that say what the log tells, in no file."""
    events = store.get_events(name) if events is None else events
    lines = HeldLines()
    if (now := last_conversation(store, name, events)) is not None:
        _write(store, name, events, now, lines)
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
    """The conversation of ``agent`` in ``view`` as its rows had it at ``through``."""
    lines = lines_of(store, agent)
    for number, row in lines.heads(agent):
        if (
            isinstance(row, dict)
            and known_until(row) <= through
            and dict(row["path"]).items() <= view.items()
        ):
            return {**row, "messages": lines.read(agent, number).messages}
    return None


def line_before_rows(store: Any, name: str, events: list[dict]) -> dict | None:
    """The conversation that ``name`` goes on with, as :meth:`SavedLines.newest` gives it.

    A store that may write has its rows then, so this is needed once. None when nothing
    was said.
    """
    now = last_conversation(store, name, events)
    if now is None or store.read_only:
        return now
    with store.as_one():
        _write(store, name, events, now, store.lines)
    logger.info("Conversation has its rows", agent=name, rows=store.lines.last(name))
    chosen = load_persisted_branch_view(store, name)
    return SavedLines(store, name, events).newest(chosen) or now


def _write(
    store: Any, name: str, events: list[dict], now: dict[str, Any], lines: Lines
) -> None:
    writer = _Writer(lines, name, events)
    current = {t: b for t, b in now["selected"].items() if t > 0 and b > 0}
    for view in _ends(events):
        if view.items() <= current.items():
            continue
        writer.earlier(view)
        writer.turns(_at_its_end(store, name, events, view), view)
    writer.earlier(current)
    writer.turns(now, current)


def _ends(events: list[dict]) -> Iterator[View]:
    """The path of every branch that no later turn goes on from."""
    paths: dict[tuple[int, int], tuple[tuple[int, int], ...]] = {}
    parents = index_parent_paths(events)
    for event in events:
        pair = turn, branch = event.get("turn_index"), event.get("branch_id")
        if pair in paths or type(turn) is not int or type(branch) is not int:
            continue
        if turn > 0 and branch > 0:
            paths[pair] = (*parents.get(event.get("event_id"), ()), pair)
    begun = {path[-2] for path in paths.values() if len(path) > 1}
    yield from (dict(path) for pair, path in paths.items() if pair not in begun)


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
        self._summaries = [
            event["event_id"] for event in events if event.get("type") in COMPACT_TYPES
        ]
        # By summary and path: the row, its messages and its ``after``.
        self._written: dict[tuple, tuple[int, list[dict], int]] = {}
        self._last: tuple[int, list[dict], int] = _NO_ROW

    def _told(self, view: View) -> list[int]:
        """The summaries on the branch ``view``, by their events."""
        if not self._summaries:
            return []
        live = select_live_event_ids(self._events, branch_view=view)
        return [one for one in self._summaries if one in live]

    def earlier(self, view: View) -> None:
        """What was said on the branch before each of its summaries."""
        for since, until in pairwise([0, *self._told(view)]):
            said = [event for event in self._events if event["event_id"] < until]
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


__all__ = [
    "carry_rows",
    "line_before_rows",
    "lines_from_log",
    "lines_of",
    "newest_through",
]
