"""Find where two logs of one creature part, and make a branch of the other one."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.core.conversation.file_note import AWAY, FILE_NOTE
from kohakuterrarium.session.history.branch_paths import index_parent_paths
from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.json_safe import json_safe
from kohakuterrarium.session.store.events.digest import COMPACT_TYPES
from kohakuterrarium.session.unused import START_EVENTS
from kohakuterrarium.terrarium.session.event_copy import comparable_event
from kohakuterrarium.utils.moment import by_clock_here

Pair = tuple[int, int]

_USED = frozenset({"token_usage", "turn_token_usage", "cache_stats"})
# Rows that alone make no second version of a turn both sides have.
_QUIET = (
    START_EVENTS
    | _USED
    | {
        "processing_start",
        "processing_complete",
        "processing_end",
        "assistant_round_start",
        "assistant_round_display",
        "assistant_round_end",
    }
)
# Written in the turn that is running, which may be older than what they are about.
_COMPACT = "compact_"
_COMPACT_PATHS = ("compact_path", "compact_source_path")


@dataclass(frozen=True)
class AwayRows:
    """The rows of one creature that only the other machine has, in order.

    ``begun`` are the rows both have of the turns that it went on with alone.
    """

    name: str
    rows: list[dict]
    begun: dict[Pair, list[dict]]
    paths: Mapping[int, tuple[Pair, ...]]
    # Ids of the rows both have.
    shared: list[int]
    # Whether something was said here too since then.
    went_on_here: bool


@dataclass
class AwayBranch:
    """Rows to append for one creature, and the branch they are on.

    ``path`` is the branch of each turn up to its end; ``parted`` is the first turn
    with another branch than the one shown here, None when nothing was said here.
    """

    rows: list[dict] = field(default_factory=list)
    path: dict[int, int] = field(default_factory=dict)
    parted: int | None = None


def _is_one(ours: Mapping[str, Any], theirs: Mapping[str, Any]) -> bool:
    """Whether two rows with one id are the same row, and not one of each side."""
    if any(ours.get(key) != theirs.get(key) for key in ("ts", "type")):
        return False
    return _said_by(ours) == _said_by(theirs)


def _said_by(row: Mapping[str, Any]) -> Any:
    # The path follows from the turn and its branch.
    said = comparable_event(dict(row))
    return json_safe({k: v for k, v in said.items() if k != "parent_branch_path"})


def _shared_rows(ours: list[dict], theirs: list[dict]) -> tuple[list[int], list[dict]]:
    """Where ``theirs`` has the rows both have, and those of ``ours``.

    The first id that each side gave to a row of its own ends what they share.
    """
    held: dict[Any, list[dict]] = {}
    for row in ours:
        held.setdefault(row.get("event_id"), []).append(row)
    places, shared = [], []
    for at, row in enumerate(theirs):
        event_id = row.get("event_id")
        if event_id is None or event_id not in held:
            continue
        same = [one for one in held[event_id] if _is_one(one, row)]
        if not same:
            break
        places.append(at)
        shared += same
    return places, shared


def _pair(row: Mapping[str, Any]) -> Pair | None:
    turn, branch = row.get("turn_index"), row.get("branch_id")
    return (turn, branch) if type(turn) is int and type(branch) is int else None


def _is_quiet(row: Mapping[str, Any]) -> bool:
    kind = str(row.get("type"))
    return kind in _QUIET or kind.startswith(_COMPACT)


def _is_notice(row: Mapping[str, Any]) -> bool:
    """Whether a row only tells of the creature, or saves what a cut left of an answer."""
    kind = str(row.get("type"))
    return kind.startswith("activity:") or row.get("finalize") == "recovered"


def _said_in(rows: Iterable[Mapping[str, Any]]) -> set[Pair]:
    """The turns, with their branches, in which ``rows`` say something."""
    pairs = {_pair(row) for row in rows if not _is_quiet(row)} - {None}
    return {pair for pair in pairs if pair[0] > 0}


def find_away_rows(name: str, ours: list[dict], theirs: list[dict]) -> AwayRows | None:
    """What ``theirs`` has after the last row both have; None when that says nothing."""
    common, both_have = _shared_rows(ours, theirs)
    end = common[-1] + 1 if common else 0
    rows = [row for row in theirs[end:] if row.get("type") not in START_EVENTS]
    said = _said_in(rows)
    if not said:
        return None
    begun: dict[Pair, list[dict]] = {pair: [] for pair in said}
    both = {_pair(row) for row in theirs[:end]}
    for row in theirs[:end]:
        if _pair(row) in said and row.get("type") not in _USED:
            begun[_pair(row)].append(row)
    both -= {None, *said}
    rows = [
        row if _pair(row) not in both else row | {"turn_index": None}
        for row in rows
        if _pair(row) not in both or str(row.get("type")).startswith(_COMPACT)
    ]
    shared = [row["event_id"] for at in common if (row := theirs[at])]
    known = {id(row) for row in both_have}
    own = _said_in(row for row in ours if id(row) not in known and not _is_notice(row))
    return AwayRows(name, rows, begun, index_parent_paths(theirs), shared, bool(own))


def make_branch(
    away: AwayRows,
    shown: Mapping[int, int],
    highest: Callable[[int], int],
    *,
    machine: str,
    part: str,
    folders: tuple[str, str],
    ahead: float = 0.0,
) -> AwayBranch:
    """Number the away rows as branches of their own and end them with a note.

    ``shown`` is the branch of each turn shown here, which stays the shown one if
    something was said here.
    ``highest`` tells the highest branch a turn has here. ``folders`` are where the
    creature worked there and works here. The note tells its times by the clock here,
    that of the other machine being ``ahead`` by so many seconds.
    """
    made = AwayBranch()
    numbers: dict[Pair, int] = {}
    taken: dict[int, int] = {}
    said: list[dict] = []

    def number(pair: Pair) -> int:
        turn, _branch = pair
        if pair not in numbers:
            taken[turn] = taken.get(turn, highest(turn)) + 1
            numbers[pair] = taken[turn]
            made.rows += [placed(row, pair) for row in away.begun.get(pair, ())]
        return numbers[pair]

    def placed(row: dict, pair: Pair) -> dict:
        path = away.paths.get(row.get("event_id"), ()) if _pair(row) else last_path
        return _with_paths(row, [*path, pair], numbers) | {
            "turn_index": pair[0],
            "branch_id": numbers[pair],
            "parent_branch_path": [
                [turn, numbers.get((turn, branch), branch)]
                for turn, branch in path
                if 0 < turn < pair[0]
            ],
        }

    first = next(row for row in away.rows if (at := _pair(row)) and at[0] > 0)
    last, last_path = _pair(first), away.paths.get(first.get("event_id"), ())
    for row in away.rows:
        own = _pair(row)
        if own is not None and own[0] <= 0:
            continue
        if own is not None:
            last, last_path = own, away.paths.get(row.get("event_id"), ())
        number(last)
        said.append(placed(row, last))
        made.rows.append(said[-1])

    end = made.rows[-1]
    made.path = {turn: branch for turn, branch in end["parent_branch_path"]}
    made.path[end["turn_index"]] = end["branch_id"]
    moved = _moved(machine, *folders)
    made.rows.append(
        {key: end[key] for key in ("turn_index", "branch_id", "parent_branch_path")}
        | moved
    )
    differing = [t for t in sorted(shown) if t > 0 and shown[t] != made.path.get(t)]
    made.parted = differing[0] if differing and away.went_on_here else None
    turn = made.parted or min(t for t in made.path if shown.get(t) != made.path[t])
    spoken = [row for row in said if not _is_quiet(row)]
    made.rows.append(
        {
            "type": FILE_NOTE,
            "kind": AWAY,
            "file": "",
            "part": part,
            "machine": machine,
            "since": by_clock_here(spoken[0].get("ts"), ahead),
            "until": by_clock_here(spoken[-1].get("ts"), ahead),
            "messages": _messages(said, made.path),
            "turn": turn,
            "here": shown.get(turn) if made.parted else None,
            "there": made.path.get(turn),
            "last": [end["turn_index"], end["branch_id"]],
        }
    )
    return made


def _with_paths(row: dict, path: list[Pair], numbers: Mapping[Pair, int]) -> dict:
    """Name the new branches in what a summary covers, and bind it to its own one."""
    if row.get("type") not in COMPACT_TYPES:
        return row
    said = {key: row[key] for key in _COMPACT_PATHS if row.get(key)}
    if not any(key in row for key in _COMPACT_PATHS):
        said = {"compact_path": path}
    elif covered := said.get("compact_source_path"):
        said["compact_source_path"] = [*covered, path[-1]]
    return row | {
        key: [
            [turn, numbers.get((turn, branch), branch)]
            for turn, branch in dict.fromkeys(map(tuple, pairs))
        ]
        for key, pairs in said.items()
    }


def _moved(machine: str, there: str, here: str) -> dict[str, Any]:
    """Tell the creature that the files of the branch are on the other machine."""
    notice = (
        f"[system] The messages before this one were made on the machine {machine!r}, "
        f"in {there or 'its folder'}. Files changed there are not in the folder used "
        f"now: {here or 'the one of this machine'}."
    )
    return {"type": "workspace_moved", "notice": notice, "pwd": here}


def _messages(rows: list[dict], path: dict[int, int]) -> int:
    """How many messages of the user and answers a chat shows of ``rows``."""
    messages = replay_conversation(rows, branch_view=path)
    return sum(
        message.get("role") in ("user", "assistant") and bool(message.get("content"))
        for message in messages
    )


__all__ = ["AwayBranch", "AwayRows", "find_away_rows", "make_branch"]
