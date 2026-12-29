"""Rows for the conversations of a file that has none.

The branch that goes on gets one for the beginning of each turn that the model still has
word for word, as if they had been written while it was worked on. What was said before
its last summary is read from the log when somebody goes there. Another branch gets one
row when it was saved, else it is read from the log too.
"""

from collections import deque
from collections.abc import Callable, Iterator
from hashlib import sha256
from operator import is_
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
from kohakuterrarium.session.conversation.older.light import read_light
from kohakuterrarium.session.store.events.digest import COMPACT_TYPES, REWOUND_EVENT
from kohakuterrarium.session.store.events.light import (
    WholeLogNeededError,
    refuse_left_out,
)
from kohakuterrarium.session.store.records.conversation.lines import (
    HeldLines,
    LineLostError,
    Lines,
    SavedLine,
    known_until,
)
from kohakuterrarium.session.store.records.conversation.snapshot import load_records
from kohakuterrarium.session.vault.held import writes as held
from kohakuterrarium.utils.progress import work_done, work_part

logger = get_logger(__name__)

View = dict[int, int]
# After these the conversation has no longer what was said before.
_BREAKS = frozenset({*COMPACT_TYPES, "context_cleared"})
_PLACE_FIELDS = frozenset({"event_id", "turn_index", "branch_id"})
_NO_ROW: tuple[int, list[dict], int] = 0, [], 0
# Of the bytes that a table keeps in memory, the part that is written with one commit, and
# that one row has at most when it has several messages. A character is up to four bytes.
_PARTS = 8


def _nothing(*_: Any) -> None:
    """Rows in memory need no commit, and a whole log no check."""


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


def lines_from_log(
    store: Any,
    name: str,
    events: list[dict],
    view: View,
    *,
    turn: int = 0,
    until: int | None = None,
) -> Lines:
    """Rows of the branch ``view`` alone as the log tells it, in no file.

    With ``turn`` they begin with what was said when that turn was asked. What was saved
    beside the log counts when it knows of no event after ``until``.
    """
    lines, view = HeldLines(), _turns_of(view)
    writer = _Writer(lines, name, events)
    if turn:
        writer.before_summary(view, turn)
    records = load_records(store, name)
    if until is not None:
        records = [one for one in records if one["watermark"] <= until]
    writer.turns(_at_its_end(store, name, events, view, records), view)
    return lines


def carry_rows(source: Any, dest: Any, agent: str, through: int) -> None:
    """Copy the rows of ``agent`` into the empty ``dest`` that know of no event after
    ``through``."""
    for number, row in lines_of(source, agent).heads(agent, oldest_first=True):
        if isinstance(row, dict) and known_until(row) <= through:
            dest.lines.copy(agent, number, row)


def newest_through(
    store: Any, agent: str, through: int, view: View
) -> dict[str, Any] | None:
    """The conversation of ``agent`` in ``view`` as it had it at the event ``through``."""
    begun = {
        (event.get("turn_index"), event.get("branch_id"))
        for event in store.get_event_fields(agent, _PLACE_FIELDS)
        if event["event_id"] <= through
    }
    then = {turn: branch for turn, branch in view.items() if (turn, branch) in begun}
    for from_log in (False, True):
        if from_log:
            events = [e for e in store.get_events(agent) if e["event_id"] <= through]
            lines = lines_from_log(store, agent, events, then, until=through)
        else:
            lines = lines_of(store, agent)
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


def line_from_log(
    store: Any,
    name: str,
    chosen: View | None = None,
    was_read: Callable[[int], None] = _nothing,
) -> dict[str, Any] | None:
    """The conversation that ``name`` goes on with, where the end of its log is not
    enough to tell; as :meth:`SavedLines.newest` gives it, None when nothing was said.

    ``chosen`` are versions of turns that were chosen since the last row. ``was_read``
    hears how many events the log gave. The long texts that the conversation leaves out
    are not kept in memory.
    """
    records = load_records(store, name)
    places = {tuple(record["path"][-1]) for record in records}
    with work_part(0, 0.5):
        events, left_out = read_light(store, name, places)
    was_read(len(events))
    with work_part(0.5, 1):
        if left_out:
            try:
                return _line(store, name, events, records, chosen, refuse_left_out)
            except WholeLogNeededError:
                logger.info("The whole log is read", agent=name)
                events = store.get_events(name)
        return _line(store, name, events, records, chosen)


def _line(
    store: Any,
    name: str,
    events: list[dict],
    records: list[dict],
    chosen: View | None,
    check: Callable[[Any], None] = _nothing,
) -> dict[str, Any] | None:
    if not is_behind(store, name, events):
        if line := SavedLines(store, name, events).newest(chosen):
            check(line["messages"])
            return line
    return line_before_rows(store, name, events, records, check)


def is_behind(store: Any, name: str, events: list[dict]) -> bool:
    """Whether an earlier KT saved a conversation in one piece that knows of more
    ``events`` than every row.

    So it is when that KT went on with the session, or when 3.0.0rc failed to write all.
    """
    segments, number = store.conversation.segments, store.lines.last(name)
    if segments is None or not number:
        return False
    saved = max((row.get("watermark") or 0 for row in segments.rows(name)), default=0)
    if not saved or (row := store.lines.head(name, number)) is None:
        return False
    return any(known_until(row) < event["event_id"] <= saved for event in events)


def line_before_rows(
    store: Any,
    name: str,
    events: list[dict],
    records: list[dict] | None = None,
    check: Callable[[Any], None] = _nothing,
) -> dict[str, Any] | None:
    """The same for a creature without rows, or whose log went on without them.

    A store that may write has its rows then, so this is needed once. ``records`` are
    its checkpoints, when they are known, and ``check`` is asked about the messages
    before they are written.
    """
    if records is None:
        records = load_records(store, name)
    with work_part(0, 0.3):
        now = last_conversation(store, name, events, records)
    if now is None:
        return None
    check(now["messages"])
    if store.read_only:
        return now
    lines = store.lines
    _empty_repeated(lines, name)
    # Rows that are committed before the last one count only with it.
    lines.begin(name)
    with work_part(0.3, 1), store.soon():
        _write(name, events, now, records, lines, store.flush)
        lines.finish(name)
    store.flush()
    logger.info("Conversation has its rows", agent=name, rows=lines.last(name))
    chosen = load_persisted_branch_view(store, name)
    line = SavedLines(store, name, events).newest(chosen) or now
    check(line["messages"])
    return line


def _turns_of(view: View) -> View:
    return {turn: b for turn, b in sorted(view.items()) if turn > 0 and b > 0}


def _write(
    name: str,
    events: list[dict],
    now: dict[str, Any],
    records: list[dict],
    lines: Lines,
    commit: Callable[[], None] = _nothing,
) -> None:
    """Rows for the branch that ``now`` is on, and before them one for each other that
    was saved.

    What of another branch was not saved is read from the log when somebody goes there.
    ``commit`` is called whenever a part of what a table keeps in memory is written.
    """
    writer, current = _Writer(lines, name, events, commit), _turns_of(now["selected"])
    left = [
        record
        for record in records
        if not dict(record["path"]).items() <= current.items()
    ]
    with work_part(0, 0.5):
        for record in _whole_ones(left, events) if left else ():
            writer.left(record)
    writer.turns(now, current)


def _empty_repeated(lines: Lines, name: str) -> None:
    """Take away what failed attempts of KT 3.0.0rc wrote a second time.

    Each of them began with the same rows as the first one, and left what it had.
    """
    attempts: list[dict[int, bytes]] = []
    for number, row in lines.heads(name, oldest_first=True):
        said = _digest(row)
        is_first = not attempts or said == next(iter(attempts[0].values()))
        if is_first and not (row or {}).get("of"):
            attempts.append({})
        if not attempts:
            return
        attempts[-1][number] = said
    for again in attempts[1:]:
        if list(again.values()) == list(attempts[0].values())[: len(again)]:
            lines.empty(name, again)


def _digest(row: Any) -> bytes:
    """What a row says, wherever it stands."""
    said = sorted({**row, "of": 0}.items()) if isinstance(row, dict) else row
    return sha256(repr(said).encode("utf-8", "surrogatepass")).digest()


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
    store: Any,
    name: str,
    events: list[dict],
    view: dict[int, int],
    records: list[dict],
) -> dict[str, Any]:
    prepared = prepare_snapshot(
        store,
        name,
        events,
        view,
        replay=replay_with_settled_tools,
        needs_replay=snapshot_needs_settled_tool_replay,
        records=records,
    )
    if prepared is not None:
        return prepared
    messages = replay_with_settled_tools(
        events, branch_view=view, include_metadata=True
    )
    return {"messages": messages}


class _Writer:
    """Writes the rows of one creature, and has them committed step by step."""

    def __init__(
        self,
        lines: Lines,
        name: str,
        events: list[dict],
        commit: Callable[[], None] = _nothing,
    ) -> None:
        self._lines, self._name, self._events = lines, name, events
        self._commit = commit
        # Characters that were written since the last commit.
        self._chars = 0
        self._latest = max((event["event_id"] for event in events), default=0)
        self._first: dict[tuple[int, int], int] = {}
        for event in events:
            pair = event.get("turn_index"), event.get("branch_id")
            self._first.setdefault(pair, event["event_id"])
        self._breaks = [
            event["event_id"] for event in events if event.get("type") in _BREAKS
        ]
        # The row that was written last, its messages and its ``after``.
        self._last: tuple[int, list[dict], int] = _NO_ROW
        # The rows of the branches that were left last.
        self._left: deque[tuple[int, list[dict], int]] = deque(maxlen=8)

    def _told(self, view: View) -> list[int]:
        """The summaries and clears on the branch ``view``, by their events."""
        if not self._breaks:
            return []
        live = select_live_event_ids(self._events, branch_view=view)
        return [one for one in self._breaks if one in live]

    def before_summary(self, view: View, turn: int) -> None:
        """What was said on the branch from the summary or clear before ``turn`` to the
        next one, if there is a next one."""
        begun, told = self._first.get((turn, view.get(turn)), 0), self._told(view)
        until = next((one for one in told if one > begun), None)
        if until is None:
            return
        said = [event for event in self._events if event["event_id"] < until]
        messages = replay_with_settled_tools(
            said, branch_view=view, include_metadata=True
        )
        path = {t: b for t, b in view.items() if self._first[t, b] < until}
        since = max((one for one in told if one < until), default=0)
        self.turns({"messages": messages, "after": until - 1}, path, since)

    def turns(
        self, found: dict[str, Any], view: View, since: int | None = None
    ) -> None:
        """A row for the beginning of each turn that ``found`` holds, and one for its end."""
        if since is None:
            since = max(self._told(view), default=0)
        messages, turn = found["messages"], 0
        self._last = _NO_ROW
        for at, message in enumerate(messages):
            work_done(at, len(messages))
            opens = (message.get("metadata") or {}).get("turn_index")
            if message.get("role") != "user" or type(opens) is not int or opens <= turn:
                continue
            if turn and opens in view:
                path = {t: b for t, b in view.items() if t < opens}
                after = max(since, self._first[opens, view[opens]] - 1)
                self._row(found, messages[:at], path, after)
            turn = opens
        self._row(found, messages, view, found.get("after", self._latest))

    def left(self, record: dict[str, Any]) -> None:
        """One row for a branch that was left, with what was saved of it."""
        messages, after = record["messages"], record["watermark"]
        # Saved one after the other, they mostly begin alike.
        self._last = max(
            (row for row in self._left if row[2] <= after),
            key=lambda row: _alike(row[1], messages),
            default=_NO_ROW,
        )
        self._row(record, messages, dict(record["path"]), after)
        self._left.append(self._last)

    def _row(
        self, found: dict[str, Any], messages: list[dict], path: View, after: int
    ) -> None:
        """What the conversation was on ``path``; in more than one row when it is long."""
        # A row goes on from one that knows of no later event, so a cut keeps both.
        number, before, _ = self._last if self._last[2] <= after else _NO_ROW
        cutoff = found.get("context_cutoff_event_id", 0)
        state = found.get("compact_state") or replayed_compact_state(messages)
        for until, chars in _in_steps(messages, _alike(before, messages)):
            said = messages[:until]
            saved = {
                "selected": path,
                "compact_state": state,
                "context_cutoff_event_id": cutoff if cutoff <= after else 0,
                "messages": before,
                "origin": (number, len(before)),
            }
            number = keep_line(self._lines, self._name, saved, said, after=after)
            before = said
            self._chars += chars
            if self._chars >= _step_chars():
                self._commit()
                self._chars = 0
        self._last = number, messages, after


def _in_steps(messages: list[dict], known: int) -> Iterator[tuple[int, int]]:
    """Up to where the ``messages`` behind the ``known`` ones go into one row each, and
    how many characters these are."""
    chars, most = 0, _step_chars()
    for at in range(known, len(messages)):
        chars += _chars(messages[at])
        if chars >= most and at + 1 < len(messages):
            yield at + 1, chars
            chars = 0
    yield len(messages), chars


def _step_chars() -> int:
    return held.KEPT_BYTES // _PARTS


def _chars(value: Any) -> int:
    """The characters of the texts in ``value``."""
    if isinstance(value, dict):
        value = value.values()
    elif not isinstance(value, (list, tuple)):
        return len(value) if isinstance(value, (str, bytes)) else 0
    return sum(map(_chars, value))


def _alike(messages: list[dict], other: list[dict]) -> int:
    """With how many equal messages both begin."""
    if len(messages) <= len(other) and all(map(is_, messages, other)):
        return len(messages)
    pairs = enumerate(zip(messages, other))
    return next((at for at, (a, b) in pairs if a != b), min(len(messages), len(other)))


__all__ = [
    "carry_rows",
    "is_behind",
    "line_before_rows",
    "line_from_log",
    "lines_from_log",
    "lines_of",
    "newest_through",
]
