"""What the turns of an agent did, counted as its events are recorded."""

from collections.abc import Iterable
from enum import IntFlag
from typing import Any

from kohakuterrarium.core.compact.shown import COMPACTION_ENDS
from kohakuterrarium.session.store.events.carried import is_carried
from kohakuterrarium.session.store.events.duplicates import records_equal
from kohakuterrarium.session.store.events.former_names import current_type

ERROR_EVENT_TYPES = frozenset({"tool_error", "subagent_error", "processing_error"})
OWN_TOKEN_TYPES = frozenset({"token_usage", "turn_token_usage"})
CHILD_TOKEN_TYPES = frozenset({"subagent_token_usage", "subagent_result"})
COMPACTED_TYPES = frozenset({"compact_complete", "compact_replace"})
# Events that say which model used the tokens recorded after them.
MODEL_TYPES = frozenset({"session_info", "activity:session_info", "subagent_call"})
# Recorded whenever a plugin did something, also long after the turn they name.
_TIMELESS_TYPES = frozenset({"plugin_hook_timing"})
_USAGE_TYPES = OWN_TOKEN_TYPES | CHILD_TOKEN_TYPES | MODEL_TYPES | COMPACTION_ENDS
_FAILED_FINAL_STATES = frozenset({"error", "interrupted", "cancelled"})


def event_failed(event: dict[str, Any]) -> bool:
    """Whether one persisted event represents failed work."""
    if (
        event.get("type") in ERROR_EVENT_TYPES
        or event.get("success") is False
        or bool(event.get("error"))
        or bool(event.get("interrupted"))
        or bool(event.get("cancelled"))
        or str(event.get("final_state") or "").lower() in _FAILED_FINAL_STATES
    ):
        return True
    if event.get("type") != "tool_result":
        return False
    exit_code = event.get("exit_code")
    if exit_code in (None, ""):
        return False
    try:
        return int(exit_code) != 0
    except (TypeError, ValueError):
        return False


def event_turn(event: dict[str, Any]) -> int | None:
    """The numbered turn an event belongs to, if it has one."""
    for key in ("turn_index", "spawned_in_turn"):
        value = event.get(key)
        if isinstance(value, int) and value > 0:
            return value
    return None


class Did(IntFlag):
    """What a turn is known for; the ``ANY`` flags also hold for turn 0."""

    RECORDED = 1
    FAILED = 2
    COMPACTED = 4
    ANY_FAILED = 8
    ANY_COMPACTED = 16


class TurnTally:
    """The turns of an agent and where its token usage is recorded.

    An event equal to the one before it is one event stored twice: it counts for
    :attr:`calls` and the ``ANY`` flags only. What a branch repeats never counts.
    """

    def __init__(self) -> None:
        self.calls = 0
        # Turn -> [flags, tool calls, first time, last time].
        self.turns: dict[int, list[Any]] = {}
        # [seq] of every event that says what was used, or by which model.
        self.usage: list[list[int]] = []
        # Positions of the rows of ``turns`` changed since the last save.
        self.dirty: set[int] = set()
        # The event folded last.
        self.previous: dict[str, Any] | None = None
        self._order: dict[int, int] = {}

    @classmethod
    def of(cls, events: Iterable[dict[str, Any]]) -> "TurnTally":
        """The tally of a whole event list; positions stand for sequences."""
        tally = cls()
        for seq, event in enumerate(events):
            tally.fold(seq, event)
        return tally

    @classmethod
    def restore(cls, calls: int, turns: list, usage: list) -> "TurnTally":
        """A saved tally; :attr:`previous` is for the caller to set."""
        tally = cls()
        tally.calls = calls
        tally.usage = [list(row) for row in usage]
        for turn, *row in turns:
            tally._order[turn] = len(tally.turns)
            tally.turns[turn] = row
        return tally

    def copy(self) -> "TurnTally":
        """The tally as it is now, for reading while events go on."""
        return TurnTally.restore(self.calls, self.rows(), self.usage)

    def rows(self) -> list[list[Any]]:
        """``[turn, flags, tool calls, first time, last time]`` in recorded order."""
        return [[turn, *row] for turn, row in self.turns.items()]

    def turns_that(self, did: Did) -> list[int]:
        """The turns with one flag, ascending."""
        return sorted(turn for turn, row in self.turns.items() if row[0] & did)

    def fold(self, seq: int, event: dict[str, Any]) -> None:
        """Count one event; they must come in the order they were recorded."""
        repeated = self.previous is not None and records_equal(self.previous, event)
        self.previous = event
        kind = current_type(event.get("type"))
        if not repeated and kind in _USAGE_TYPES:
            self.usage.append([seq])
        if is_carried(event):
            return
        call, compacted = kind == "tool_call", kind in COMPACTED_TYPES
        failed = not call and event_failed(event)
        if call:
            self.calls += 1
        elif failed or compacted:
            turn = event.get("turn_index")
            turn = turn if isinstance(turn, int) else event.get("spawned_in_turn")
            if isinstance(turn, int):
                self._row(turn)[0] |= Did.ANY_FAILED if failed else Did.ANY_COMPACTED
        turn = event_turn(event)
        if repeated or turn is None:
            return
        row = self._row(turn)
        row[0] |= Did.RECORDED
        if call:
            row[1] += 1
        elif kind not in OWN_TOKEN_TYPES and (failed or compacted):
            row[0] |= Did.FAILED if failed else Did.COMPACTED
        ts = event.get("ts")
        if ts is not None and kind not in _TIMELESS_TYPES:
            row[2] = ts if row[2] is None else min(row[2], ts)
            row[3] = ts if row[3] is None else max(row[3], ts)

    def _row(self, turn: int) -> list[Any]:
        row = self.turns.get(turn)
        if row is None:
            self._order[turn] = len(self.turns)
            row = self.turns[turn] = [0, 0, None, None]
        self.dirty.add(self._order[turn])
        return row


def usage_among(events: list[dict[str, Any]]) -> tuple[list[dict], TurnTally]:
    """The events of a whole list that say what was used, and its tally."""
    tally = TurnTally.of(events)
    return [events[at] for (at,) in tally.usage], tally
