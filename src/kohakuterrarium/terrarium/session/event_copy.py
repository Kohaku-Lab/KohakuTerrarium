"""Copy one session store's events into another for graph split / merge."""

from collections import deque
from collections.abc import Iterator

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.vault.io import READ_CHUNK
from kohakuterrarium.terrarium.session.event_ids import EventIdMap, remap_references

# Compaction records are matched by content: their id references depend on
# which store the record was written to.
_POSITIONAL_FIELDS = frozenset(
    {
        "event_id",
        "replaced_from_event_id",
        "replaced_to_event_id",
        "compact_result_event_ids",
    }
)

# Copying ahead ends once a pass finds this few new rows, or after this many
# passes when the source records faster.
_TAIL_ROWS = 32
_WARM_PASSES = 8


def _comparable_event(event: dict) -> dict:
    """Event payload as ``append_event`` would store it, minus positional ids.

    A copy gains ``spawned_in_turn = turn_index`` when the original predates
    that field, so both sides are normalised before prefix comparison.
    """
    payload = {k: v for k, v in event.items() if k not in _POSITIONAL_FIELDS}
    turn_index = payload.get("turn_index")
    if turn_index is not None and "spawned_in_turn" not in payload:
        payload["spawned_in_turn"] = turn_index
    return payload


class _Namespace:
    """Copy position of one event namespace."""

    def __init__(self, shared: int) -> None:
        self.ids = EventIdMap()
        self.next = 0
        # Destination rows still to compare: read ones, then ``held_next..held_end``.
        self.held: deque[dict] = deque()
        self.held_next = 0
        self.held_end = shared
        # Numbered but not yet written when the copy passed them.
        self.late: list[int] = []


class EventCopy:
    """Resumable copy of every event of ``src`` that ``dst`` does not have.

    A shared prefix is matched instead of copied. :meth:`warm` works in bounded
    pieces, so writers of either store can interleave; :meth:`run` then adds
    what ``src`` recorded meanwhile.
    """

    def __init__(self, src: SessionStore, dst: SessionStore) -> None:
        self.src = src
        self.dst = dst
        self.appended = 0
        self._namespaces: dict[str, _Namespace] = {}
        # Where the destination ended when the copy began.
        self._dst_ends: dict[str, int] | None = None

    @property
    def event_ids(self) -> dict[str, EventIdMap]:
        """Source → destination ids per namespace."""
        return {agent: at.ids for agent, at in self._namespaces.items()}

    def warm(self) -> Iterator[None]:
        """Copy ahead while ``src`` records; yield after each bounded piece."""
        for _ in range(_WARM_PASSES):
            copied = 0
            for rows in self._pass():
                copied += rows
                yield
            if copied <= _TAIL_ROWS:
                return

    def run(self) -> None:
        """Copy everything ``src`` holds now (blocking)."""
        for _ in self._pass():
            pass

    def _pass(self) -> Iterator[int]:
        """Copy up to where ``src`` ends now; yield the size of each piece."""
        if self._dst_ends is None:
            self._dst_ends = self.dst.event_ends()
        for agent, end in self.src.event_ends().items():
            at = self._namespaces.get(agent)
            if at is None:
                at = _Namespace(self._dst_ends.get(agent, 0))
                self._namespaces[agent] = at
            if late := self._late_rows(agent, at):
                self._copy(agent, at, late)
                yield len(late)
            while at.next < end:
                stop = min(end, at.next + READ_CHUNK)
                written = set(self.src.event_seqs(agent, at.next, stop))
                at.late += [seq for seq in range(at.next, stop) if seq not in written]
                rows = [
                    event for _, event in self.src.iter_events(agent, at.next, stop)
                ]
                self._copy(agent, at, rows)
                at.next = stop
                yield len(rows)

    def _held_row(self, agent: str, at: _Namespace) -> dict | None:
        """Take the next destination row to compare, or None after the last."""
        while not at.held and at.held_next < at.held_end:
            stop = min(at.held_end, at.held_next + READ_CHUNK)
            rows = self.dst.iter_events(agent, at.held_next, stop)
            at.held.extend(event for _, event in rows)
            at.held_next = stop
        return at.held.popleft() if at.held else None

    def _late_rows(self, agent: str, at: _Namespace) -> list[dict]:
        if not at.late:
            return []
        written = set(self.src.event_seqs(agent, at.late[0], at.late[-1] + 1))
        arrived = [seq for seq in at.late if seq in written]
        at.late = [seq for seq in at.late if seq not in written]
        found = self.src.get_events_at_seqs(agent, arrived)
        return [found[seq] for seq in sorted(found)]

    def _copy(self, agent: str, at: _Namespace, rows: list[dict]) -> None:
        ids = at.ids
        copied = 0
        while copied < len(rows) and (old := self._held_row(agent, at)) is not None:
            new = remap_references(rows[copied], ids)
            if _comparable_event(old) != _comparable_event(new):
                # The logs differ from here on; nothing later is shared.
                at.held.clear()
                at.held_next = at.held_end
                break
            ids.add(new["event_id"], old["event_id"])
            copied += 1
        if copied < len(rows):
            self.appended += self.dst.append_events(
                agent,
                rows[copied:],
                translate=lambda row: remap_references(row, ids),
                placed=lambda row, event_id: ids.add(row["event_id"], event_id),
            )
