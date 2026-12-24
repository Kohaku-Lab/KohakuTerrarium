"""Find the record names that hold consecutive parts of one creature's history.

A creature keeps one record name for life. In a file where it was recorded
under a new name from some turn on, the later name's first turn continues the
turn count of the earlier one; that continuity identifies the parts.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.session.store.events.seq_index import event_seq
from kohakuterrarium.session.vault.io import key_text, read_values, scan_keys
from kohakuterrarium.terrarium.creature.ids import (
    _decode_creature_name,
    is_minted_key,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Rows read from the front of a namespace to learn the turn it starts at, and from its
# end to learn the turn it reached.
_HEAD_ROWS = _TAIL_ROWS = 64
_TURN_OPEN = "processing_start"
_OPENERS = frozenset({"user_input", "user_message", _TURN_OPEN})
_HOOK_TIMING = "plugin_hook_timing"


@dataclass(frozen=True, slots=True)
class _Row:
    event_id: int
    seq: int
    turn: int
    branch: int
    kind: str


@dataclass(slots=True)
class Chain:
    """The later names of one history and its row ranges in recorded order.

    A segment is ``[name, first_seq, last_seq]``.
    """

    names: list[str] = field(default_factory=list)
    segments: list[list] = field(default_factory=list)

    def to_record(self) -> dict[str, list]:
        return {"names": self.names, "segments": self.segments}


def chain_from_record(raw: Any) -> Chain | None:
    """Parse a stored chain; ``None`` when it is malformed."""
    if not isinstance(raw, dict):
        return None
    names, segments = raw.get("names"), raw.get("segments")
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        return None
    if not isinstance(segments, list):
        return None
    for segment in segments:
        if not isinstance(segment, (list, tuple)) or len(segment) != 3:
            return None
        name, first, last = segment
        if not isinstance(name, str) or type(first) is not int or type(last) is not int:
            return None
    return Chain(list(names), [list(segment) for segment in segments])


def live_creatures(manifest: Any) -> dict[str, set[str] | None]:
    """Each manifest creature's record name with the names it may have started as."""
    creatures = manifest.get("creatures") if isinstance(manifest, dict) else None
    out: dict[str, set[str] | None] = {}
    for item in creatures if isinstance(creatures, (list, tuple)) else ():
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            continue
        if item.get("display_name") and is_minted_key(
            item["name"],
            str(item.get("creature_id") or ""),
            item.get("former_ids") or (),
        ):
            out[item["name"]] = None
            continue
        stem = _decode_creature_name(str(item.get("creature_id") or ""))
        out[item["name"]] = {str(item.get("config_name") or ""), stem} - {""}
    return out


def _rows(events: Any, keys: list[tuple[int, Any]]) -> list[_Row] | None:
    seq_of = {key_text(key): seq for seq, key in keys}
    out: list[_Row] = []
    for key, event in read_values(events, [key for _, key in keys], what="event"):
        if not isinstance(event, dict) or type(event.get("event_id")) is not int:
            return None
        turn, branch = event.get("turn_index"), event.get("branch_id")
        out.append(
            _Row(
                event["event_id"],
                seq_of[key_text(key)],
                turn if type(turn) is int and turn > 0 else 0,
                branch if type(branch) is int else 0,
                str(event.get("type") or ""),
            )
        )
    return out


def _first_turn_row(rows: Iterable[_Row]) -> _Row | None:
    """The first row of a turn; a hook timing only when there is nothing else."""
    timing = None
    for row in rows:
        if row.turn and row.kind != _HOOK_TIMING:
            return row
        if row.turn and timing is None:
            timing = row
    return timing


def _continues(head: list[_Row] | None) -> bool:
    """Whether a namespace starts later than the beginning of its creature's turn 1."""
    first = _first_turn_row(head or [])
    if first is None:
        return False
    if first.turn > 1 or first.branch > 1:
        return True
    return not any(row.turn == 1 and row.kind == _TURN_OPEN for row in head)


def _follows(row: _Row | None, turn: int) -> bool:
    """Whether ``row`` is the next turn, more of ``turn``, or a rerun of a past one."""
    if row is None or not turn:
        return False
    if row.turn == turn + 1 or (row.turn == turn and row.kind not in _OPENERS):
        return True
    return row.branch > 1 and row.turn <= turn


def _precedes(earlier: list[_Row], later: list[_Row]) -> bool:
    """Whether ``later`` takes over the turn count where ``earlier`` leaves it."""
    start = later[0].event_id
    reached = max((row.turn for row in earlier if row.event_id < start), default=0)
    if not _follows(_first_turn_row(later), reached):
        return False
    # ``earlier`` may only resume where ``later`` had left the count in turn.
    resumed = _first_turn_row(row for row in earlier if row.event_id > start)
    if resumed is None:
        return True
    between = (row.turn for row in later if row.event_id < resumed.event_id)
    return _follows(resumed, max(between, default=0))


def _predecessor(
    name: str, rows: dict[str, list[_Row]], origins: set[str]
) -> str | None:
    found = [
        other
        for other in rows
        if other != name and rows[other] and _precedes(rows[other], rows[name])
    ]
    if len(found) > 1:
        found = [other for other in found if _clean(other) in origins]
    return found[0] if len(found) == 1 else None


def _ends(
    events: Any,
    keys: dict[str, list[tuple[int, Any]]],
    heads: dict[str, list[_Row] | None],
    late: set[str],
) -> dict[str, list[_Row]]:
    """The first and last rows of each namespace, when they tell as much as all rows.

    That is so where each namespace ends before the next one starts. Several of them
    with a late one among them are read whole, as more than one may precede it.
    """
    if late and len(keys) > 2:
        return {}
    rows = {}
    for name, own in keys.items():
        head, tail = heads[name], _rows(events, own[_HEAD_ROWS:][-_TAIL_ROWS:])
        if head is None or tail is None:
            return {}
        rows[name] = [*head, *tail]
    spans = sorted((own[0].event_id, own[-1].event_id) for own in rows.values() if own)
    in_sequence = all(one[1] < after[0] for one, after in zip(spans, spans[1:]))
    return rows if in_sequence else {}


def _groups(
    rows: dict[str, list[_Row]], late: set[str], origins: set[str]
) -> dict[str, set[str]]:
    """Each namespace with those that are parts of the same history."""
    group: dict[str, set[str]] = {name: {name} for name in rows}
    for name in sorted(late, key=lambda n: rows[n][0].event_id):
        earlier = _predecessor(name, rows, origins)
        if earlier is None:
            continue
        joined = group[name] | group[earlier]
        for member in joined:
            group[member] = joined
    return group


def _clean(name: str) -> str:
    """``name`` as it appears at the front of a creature id."""
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name)


def _build(names: set[str], rows: dict[str, list[_Row]], empty: list[str]) -> Chain:
    merged = sorted(
        ((row, name) for name in names for row in rows[name]),
        key=lambda pair: (pair[0].event_id, pair[0].seq),
    )
    chain = Chain()
    for row, name in merged:
        last = chain.segments[-1] if chain.segments else None
        if last is not None and last[0] == name and row.seq > last[2]:
            last[2] = row.seq
        else:
            chain.segments.append([name, row.seq, row.seq])
    order = dict.fromkeys(segment[0] for segment in chain.segments)
    chain.names = [*list(order)[1:], *empty]
    return chain


def find_chains(
    events: Any,
    namespaces: set[str],
    live: dict[str, set[str] | None],
    chatted: set[str],
) -> dict[str, Chain]:
    """Chains keyed by the first record name of each split history.

    ``live`` comes from :func:`live_creatures`; ``chatted`` names the creatures
    that spoke although they have no rows of their own. Only a chain that belongs
    to exactly one live creature is returned; an ambiguous one is logged and left
    alone.
    """
    fixed = {name for name, origins in live.items() if origins is None}
    namespaces = namespaces - fixed
    live = {name: origins for name, origins in live.items() if origins is not None}
    if not live or not namespaces - set(live):
        return {}
    keys = {
        name: sorted(
            (seq, key)
            for key in scan_keys(events, f"{name}:e")
            if (seq := event_seq(key, name)) is not None
        )
        for name in namespaces
    }
    heads = {name: _rows(events, keys[name][:_HEAD_ROWS]) for name in namespaces}
    silent = {name for name in live if name not in namespaces and name in chatted}
    late = {name for name, head in heads.items() if _continues(head)}
    if not silent and not late:
        return {}
    origins = {_clean(name) for names in live.values() for name in names}
    rows = _ends(events, keys, heads, late)
    group = _groups(rows, late, origins) if rows else {}
    if not rows or any(len(group[name]) < 2 for name in late):
        rows = {}
        for name in namespaces:
            loaded = _rows(events, keys[name])
            if loaded is None:
                return {}
            rows[name] = loaded
        group = _groups(rows, late, origins)
        for name in late:
            if len(group[name]) < 2:
                logger.warning("History starts mid-session", creature=name)

    chains: dict[str, Chain] = {}
    for names in {id(names): names for names in group.values()}.values():
        owners = [name for name in names if name in live]
        empty = [
            name
            for name in silent
            if not owners
            and {_clean(n) for n in live[name]} & {_clean(n) for n in names}
        ]
        if len(owners) + len(empty) != 1 or len(names) + len(empty) < 2:
            continue
        chain = _build(names, rows, empty)
        chains[chain.segments[0][0]] = chain
    return chains
