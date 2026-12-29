"""The conversations of a creature as its session has them.

The rows of :class:`Lines` say what the model was given. Behind the last one the log has
what a kill left of the next: a half answer, the ends of calls, a message.
"""

from collections.abc import Collection, Iterator, Mapping
from copy import deepcopy
from functools import cached_property
from itertools import takewhile
from operator import is_
from typing import Any, NamedTuple

from kohakuterrarium.core.compact.branch import compact_source_path_from_event
from kohakuterrarium.core.conversation.locator import is_summary
from kohakuterrarium.core.conversation.settled_identity import running_in_text
from kohakuterrarium.core.conversation.slips import join_loose_slips
from kohakuterrarium.session.history.branch_paths import index_parent_paths
from kohakuterrarium.session.history.replay import (
    REWOUND_EVENT,
    resolve_selected_branches,
    select_live_event_ids,
)
from kohakuterrarium.session.history.settled import (
    awaited_in,
    replay_with_settled_tools,
    settled_answers,
)
from kohakuterrarium.session.history.subagent_calls import as_function_calls
from kohakuterrarium.session.history.told import JOB_TOLD, OWED, ended_jobs
from kohakuterrarium.session.store.events.carried import is_repeated
from kohakuterrarium.session.store.events.digest import COMPACT_TYPES, job_of
from kohakuterrarium.session.store.records.conversation.lines import (
    LineLostError,
    LineRow,
    Lines,
    SavedLine,
    begins_anew,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Written with a row of the conversation, which says it.
_REWRITES = frozenset({*COMPACT_TYPES, REWOUND_EVENT, "context_cleared"})
_OF_A_CALL = frozenset({"tool_call", "tool_result", JOB_TOLD})
_WORDS = frozenset({"text_chunk", "assistant_message"})
_NOWHERE = None, None
# How many answers back the end of a job may stand that no message tells yet.
_ANSWERS_BACK = 3
# The answer to a call that nobody finished.
LOST = "Interrupted: Interrupted by session resume"


def _open_calls(messages: list[dict]) -> list[str]:
    """The ids of the calls at the end that have no answer yet."""
    answered = set()
    for message in reversed(messages):
        if message.get("role") == "tool":
            answered.add(message.get("tool_call_id"))
            continue
        calls = message.get("tool_calls") or []
        return [call["id"] for call in calls if call["id"] not in answered]
    return []


def _asks_in(message: dict, turn: int, branch: int) -> bool:
    """Whether ``message`` is what the user asked in this version of a turn."""
    metadata = message.get("metadata") or {}
    pair = metadata.get("turn_index"), metadata.get("branch_id")
    return (
        message["role"] == "user"
        and pair == (turn, branch)
        and not metadata.get("kind")
    )


def _without_words_of(line: SavedLine, behind: list[dict]) -> list[dict]:
    """``behind`` without the words of the answer that ``line`` ends with.

    An answer that was broken off is in the conversation before the log has its end.
    """
    if not line.messages or line.messages[-1]["role"] != "assistant":
        return behind
    place = tuple(line.row["path"][-1]) if line.row["path"] else ()

    def is_of_it(event: dict) -> bool:
        pair = event.get("turn_index"), event.get("branch_id")
        return event.get("type") != "assistant_round_start" and pair in (
            place,
            _NOWHERE,
        )

    count = len(list(takewhile(is_of_it, behind)))
    said = [one for one in behind[:count] if one.get("type") not in _WORDS]
    return said + behind[count:]


def _tells_of(message: dict, turn: int) -> bool:
    """Whether ``message`` is a summary that may know of ``turn`` or what came later."""
    if not is_summary(message):
        return False
    inputs = compact_source_path_from_event(message.get("metadata") or {})
    return inputs is None or any(one >= turn for one, _ in inputs)


def _answers_back(lines: Lines, name: str, line: SavedLine) -> int:
    """The newest event that the log had some answers before the end of ``line``."""
    row, left = line.row, _ANSWERS_BACK
    while before := row["of"]:
        last = row["pieces"][-1] if row["pieces"] else None
        left -= isinstance(last, dict) and last["role"] == "assistant"
        if not left:
            break
        if (row := lines.head(name, before)) is None:
            return line.row["after"]
    return row["after"]


class SavedLines:
    """What the session of ``store`` has of the conversations of ``name``.

    ``events`` is the log of the creature, or its end; then ``pairs`` are the versions of
    turns that it has. A row counts once the log has something of the version of the turn
    it stands in. ``lines`` are other rows than those of the store.
    """

    def __init__(
        self,
        store: Any,
        name: str,
        events: list[dict],
        pairs: Collection[tuple[int, int]] = (),
        lines: Lines | None = None,
    ) -> None:
        self._lines, self._name = lines or store.lines, name
        self.events = as_function_calls(events)
        self._pairs = {
            (event.get("turn_index"), event.get("branch_id")) for event in self.events
        }.union(pairs)

    @cached_property
    def _paths(self) -> dict[int, tuple[tuple[int, int], ...]]:
        return index_parent_paths(self.events)

    def _rows(self) -> Iterator[tuple[int, dict[int, int], int]]:
        """Number, path and ``after`` of every row that counts, newest first.

        In place of a damaged one stands the one before it, with what the log has since.
        """
        for number, row in self._lines.heads(self._name):
            if not isinstance(row, dict):
                logger.warning("Row lost", agent=self._name, row=number)
                continue
            path = row["path"]
            if not path or tuple(path[-1]) in self._pairs:
                yield number, {turn: branch for turn, branch in path}, row["after"]

    def newest(self, view: Mapping[int, int] | None = None) -> dict[str, Any] | None:
        """The conversation that the creature had last, for when it goes on from there.

        ``view`` are versions of turns that were chosen since. None without rows, or
        when the log went on without them.
        """
        for number, path, after in self._rows():
            chosen = {**path, **(view or {})}
            if any(chosen[turn] != branch for turn, branch in path.items()):
                found = self.on(
                    resolve_selected_branches(self.events, self._paths, view)
                )
                return found and self._at_rest(found, lost_too=True)
            if self._went_on_elsewhere(path, after):
                return None
            known = resolve_selected_branches(self._along(path), self._paths, path)
            last = max(path, default=0)
            later = {turn: branch for turn, branch in known.items() if turn > last}
            found = self._completed(number, path | later)
            return found and self._at_rest(found, lost_too=True)
        return None

    def _along(self, path: dict[int, int]) -> list[dict]:
        """The events that go on from ``path``; the end of a log may not have the turns
        that tell so of the others."""
        return [
            event
            for event in self.events
            if all(
                path.get(turn, branch) == branch
                for turn, branch in self._paths.get(event["event_id"], ())
            )
        ]

    def _went_on_elsewhere(self, path: dict[int, int], after: int) -> bool:
        """Whether the log has a turn since ``after`` that does not go on from ``path``
        and that no row knows of.

        The end of a job from another branch is recorded there, and no such turn.
        """
        apart = set()
        for event in self.events:
            pair = turn, branch = event.get("turn_index"), event.get("branch_id")
            if event["event_id"] <= after or not turn or not branch:
                continue
            lineage = *self._paths.get(event["event_id"], ()), pair
            if any(path.get(one, other) != other for one, other in lineage):
                apart.add(pair)
        if not apart:
            return False
        rows = (row for _, row in self._lines.heads(self._name))
        known = {tuple(row["path"][-1]) for row in rows if row and row["path"]}
        return not apart <= known

    def _at_rest(self, found: dict[str, Any], *, lost_too: bool) -> dict[str, Any]:
        """``found`` when no job runs any more: what still says so has the end of it.

        ``lost_too``: also that of a job whose end nobody recorded.
        """
        messages, view = found["messages"], found["selected"]
        awaited, taken_for_ended = awaited_in(messages)
        answers = settled_answers(self.events, awaited, view, lost_too=lost_too)
        answers |= settled_answers(self.events, taken_for_ended, view)
        kept = [answers.get(at, one) for at, one in enumerate(messages)]
        changed = sorted({*found.get("changed", ()), *answers})
        return {**found, "messages": kept, "changed": changed}

    def on(self, view: Mapping[int, int]) -> dict[str, Any] | None:
        """The conversation at the end of the branch that ``view`` names turn by turn.

        None when no row holds it, as for a branch from before there were rows, or
        when the log went on without them.
        """
        view = {turn: branch for turn, branch in view.items() if turn > 0}
        best = 0, 0, 0
        for number, path, after in self._rows():
            if path == view:
                found = self._completed(number, view)
                return found and self._at_rest(found, lost_too=False)
            if path.items() <= view.items():
                best = max(best, (max(path, default=0), number, after))
        turn, number, after = best
        if not number:
            return None
        begun = [
            event["event_id"]
            for event in self.events
            if (at := event.get("turn_index") or 0) > turn
            and view.get(at) == event.get("branch_id")
        ]
        if min(begun, default=0) <= after:
            return None
        found = self._completed(number, view)
        return found and self._at_rest(found, lost_too=False)

    def up_to_question(self, view: Mapping[int, int], turn: int) -> dict | None:
        """The conversation up to the question of ``turn``, with it as the last message.

        As it stands now, with a summary of what lies before, or as the question was
        asked where a later summary has taken it in.
        """
        path = {one: branch for one, branch in view.items() if 0 < one <= turn}
        first = last = 0
        for number, other, _ in self._rows():
            if path.items() <= other.items():
                last = last or number
                first = number
        for number in filter(None, (last, first)):
            if (line := self._read(number)) is None:
                continue
            for at, message in enumerate(line.messages):
                if _asks_in(message, turn, path.get(turn, 0)):
                    return self._prepared(line, line.messages[: at + 1], path)
                if number != first and _tells_of(message, turn):
                    break
        return None

    def _read(self, number: int) -> SavedLine | None:
        try:
            return self._lines.read(self._name, number)
        except LineLostError as error:
            logger.warning("Conversation read from the log", error=str(error))
            return None

    def _prepared(self, line: SavedLine, messages: list[dict], view: dict) -> dict:
        return {
            "messages": messages,
            "compact_state": line.row["compact"],
            "context_cutoff_event_id": line.row.get("cutoff", 0),
            "selected": view,
            # The row that has the first of these messages, and how many.
            "origin": (line.number, min(len(messages), len(line.messages))),
        }

    def _completed(self, number: int, view: dict[int, int]) -> dict[str, Any] | None:
        """The row with what the log has behind it on ``view``.

        None when a compaction, a rewind or ``/clear`` there has no row, as when a KT
        that writes none went on with the session, or when the row cannot be read.
        """
        if (line := self._read(number)) is None:
            return None
        after, waiting = line.row["after"], set(_open_calls(line.messages))
        live = select_live_event_ids(
            self.events, branch_view=view, parent_paths=self._paths
        )
        known = line.row.get("upto", line.row["after"])
        if any(
            event["event_id"] > known
            and event.get("type") in _REWRITES
            and event["event_id"] in live
            for event in self.events
        ):
            return None
        asked = {
            job_of(event)
            for event in self.events
            if event.get("type") == "tool_call"
            and event["event_id"] in live
            and str(event.get("tool_call_id") or job_of(event)) in waiting
        }
        untold = self._untold(line, live)
        held = {
            (metadata.get("turn_index"), metadata.get("branch_id"))
            for message in line.messages
            if message["role"] == "user" and (metadata := message.get("metadata"))
        }
        behind = [
            event
            for event in self.events
            if event["event_id"] in live
            and event.get("type") not in _REWRITES
            and not is_repeated(event)
            and not (
                event.get("type") == "user_message"
                and (event.get("turn_index"), event.get("branch_id")) in held
            )
            and (
                event["event_id"] > after
                or event.get("type") in _OF_A_CALL
                and job_of(event) in asked
                or event.get("type") == "tool_result"
                and job_of(event) in untold
            )
        ]
        behind = _without_words_of(line, behind)
        rest = self._rest(line.messages, behind, view)
        messages = [*line.messages[:-1], *deepcopy(line.messages[-1:])]
        # Slips that were put on the last message after the row was written.
        joined = join_loose_slips(messages, rest)
        changed = [len(messages) - 1] if messages and len(joined) < len(rest) else []
        found = self._prepared(line, [*messages, *joined], view)
        return {**found, "changed": changed}

    def _untold(self, line: SavedLine, live: Collection[int]) -> set[str]:
        """The jobs that ended before the end of ``line`` and that no message tells:
        while the model wrote, or in the background."""
        begun, after = _answers_back(self._lines, self._name, line), line.row["after"]
        runs = running_in_text(line.messages)
        ended = {
            job_of(event)
            for event in self.events
            if event.get("type") == "tool_result"
            and event["event_id"] <= after
            and (event.get(OWED) and event["event_id"] > begun or job_of(event) in runs)
            and event["event_id"] in live
            and not is_repeated(event)
        }
        if not ended:
            return ended
        known = [one.get("metadata") or {} for one in line.messages]
        told = {str(job) for one in known for job in one.get("job_ids") or ()}
        told |= {str(one["job_id"]) for one in known if one.get("job_id")}
        rows = [event for event in self.events if event["event_id"] in live]
        return ended - told - ended_jobs(rows)

    def _rest(
        self, messages: list[dict], behind: list[dict], view: dict[int, int]
    ) -> list[dict]:
        """What ``behind`` puts behind ``messages``: the answers to its open calls first."""
        said = []
        if behind:
            said = replay_with_settled_tools(
                behind, branch_view=view, include_metadata=True, resumable=True
            )
        waiting = _open_calls(messages)
        answers = {
            message["tool_call_id"]: message
            for message in said
            if message.get("tool_call_id") in waiting
        }
        rest = [
            answers.get(call, {"role": "tool", "tool_call_id": call, "content": LOST})
            for call in waiting
        ]
        for message in said:
            calls = {call["id"] for call in message.get("tool_calls") or ()}
            if message.get("tool_call_id") not in answers and not calls & set(waiting):
                rest.append(message)
        return rest


class LogEnd(NamedTuple):
    """The end of a log, with what stands before it of the jobs that are awaited."""

    events: list[dict]
    pairs: frozenset[tuple[int, int]]
    # How far the part reaches back.
    skipped: int


def _begun_before(lines: Lines, name: str, line: SavedLine) -> int:
    """The event behind which the log has all that ``line`` does not hold yet.

    Its open calls are recorded behind the last row that did not have them.
    """
    waiting = set(_open_calls(line.messages))
    while waiting & {
        call["id"] for one in line.messages for call in one.get("tool_calls") or ()
    }:
        if not (before := line.row["of"]):
            return 0
        line = lines.read(name, before)
    return line.row["after"]


def read_log_end(
    store: Any, name: str, chosen: Mapping[int, int] | None = None
) -> LogEnd | None:
    """The part of the log that :meth:`SavedLines.newest` needs, by the index of the log.

    None when only the whole log can answer.
    """
    digest = store.event_digest(name)
    with store.digest_lock:
        if not (digest.regular and digest.complete):
            return None
        pairs = frozenset(digest.pairs)
    for number, row in store.lines.heads(name):
        if not isinstance(row, dict):
            return None
        path = row["path"]
        if not path or tuple(path[-1]) in pairs:
            break
    else:
        return None
    if any((chosen or {}).get(turn, branch) != branch for turn, branch in path):
        return None
    line = store.lines.read(name, number)
    begun = min(
        _begun_before(store.lines, name, line), _answers_back(store.lines, name, line)
    )
    awaited = running_in_text(line.messages).union(*awaited_in(line.messages))
    with store.digest_lock:
        floor = digest.seq_floor(begun)
        wanted = [row[0] for row in digest.jobs if row[2] in awaited and row[0] < floor]
    if floor <= 0:
        return None
    kept = store.get_events_at_seqs(name, sorted(wanted))
    events = [
        *(kept[seq] for seq in sorted(kept)),
        *store.get_events_from_seq(name, floor),
    ]
    return LogEnd(events, pairs, floor)


def keep_line(
    lines: Lines,
    name: str,
    saved: dict[str, Any],
    messages: list[dict],
    *,
    after: int,
) -> int:
    """Write ``messages`` as what became of the conversation ``saved``.

    ``saved`` is as :class:`SavedLines` gives it, or without an ``origin`` when the
    session had no row of it. Returns the number of the row.
    """
    number, count = saved.get("origin", (0, 0))
    changed = saved.get("changed", ())
    known = saved["messages"]
    goes_on = count == len(known) <= len(messages) and not changed
    if count and goes_on and all(map(is_, known, messages)):
        return _keep(lines, name, saved, [(0, count), *messages[count:]], after)
    # What stands in front is mostly the same, and so is what stands behind a summary.
    moved = max(0, count - len(messages)) if number else 0
    pieces: list[Any] = []
    for at, message in enumerate(messages):
        if at < count and at not in changed and message == known[at]:
            place = at
        elif moved and at + moved < count and message == known[at + moved]:
            place = at + moved
        else:
            pieces.append(message)
            continue
        if pieces and isinstance(pieces[-1], tuple) and pieces[-1][1] == place:
            pieces[-1] = pieces[-1][0], place + 1
        else:
            pieces.append((place, place + 1))
    if begins_anew(pieces, count):
        pieces = list(messages)
    return _keep(lines, name, saved, pieces, after)


def _keep(
    lines: Lines, name: str, saved: dict[str, Any], pieces: list[Any], after: int
) -> int:
    path = [[turn, branch] for turn, branch in sorted(saved["selected"].items())]
    row = LineRow(
        of=saved.get("origin", (0, 0))[0],
        pieces=pieces,
        path=[pair for pair in path if pair[0] > 0 and pair[1] > 0],
        after=after,
        compact=saved["compact_state"],
        cutoff=saved["context_cutoff_event_id"],
    )
    return lines.add(name, row)


__all__ = ["LOST", "LogEnd", "SavedLines", "keep_line", "read_log_end"]
