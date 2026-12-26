"""What a file lacks of the session that this process has, when it is an earlier state of it."""

from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass
from typing import Any

EVENTS, META = "events", "meta"
SESSION, LAST_ACTIVE = b"session_id", b"last_active"
ABSENT = object()
# Rows of one table, a deleted one as ``ABSENT``.
Rows = list[tuple[bytes, Any]]


# How long the rows of a commit are kept, and how many: a drive that is pulled out can
# lack them, as no system writes at once.
_RECENT_SECONDS, _RECENT_ROWS = 60.0, 4000


class NotEarlierError(Exception):
    """A file is another session, or one that went on without this process."""


@dataclass(frozen=True, slots=True)
class Waiting:
    """What is in memory only of one table: its rows, and the keys deleted there."""

    rows: dict[bytes, Any]
    gone: list[bytes]


class Recent:
    """The rows committed in the last time, and of a table the last one ``before``."""

    def __init__(self) -> None:
        # By age.
        self._rows: dict[tuple[str, bytes], tuple[float, Any]] = {}
        self.before: dict[str, tuple[bytes, Any]] = {}

    def add(self, now: float, written: Mapping[str, Rows]) -> None:
        """Take the rows of the commit that was made at ``now``."""
        kept = self._rows
        for name, rows in written.items():
            for key, value in rows:
                kept.pop((name, key), None)
                kept[name, key] = now, value
        while kept:
            (name, key), (at, value) = next(iter(kept.items()))
            if now - at <= _RECENT_SECONDS and len(kept) <= _RECENT_ROWS:
                break
            del kept[name, key]
            if value is not ABSENT:
                self.before[name] = key, value
            elif self.before.get(name, (None,))[0] == key:
                del self.before[name]

    def of(self, table: str) -> dict[bytes, Any]:
        """The rows of ``table``, a deleted one as ``ABSENT``."""
        rows = self._rows.items()
        return {key: value for (name, key), (_, value) in rows if name == table}


def differ(there: Any, waited: Any) -> bool:
    """Whether both are events, and not the same one."""
    if not isinstance(there, dict) or not isinstance(waited, dict):
        return False
    return any(there.get(key) != waited.get(key) for key in ("event_id", "type"))


def _is_same(one: Any, other: Any) -> bool:
    try:
        return type(one) is type(other) and bool(one == other)
    except ValueError:
        return False


def _side_by_side(one: Any, other: Any) -> Iterator[tuple[bytes, Any, Any]]:
    """The rows of two tables by key, ``ABSENT`` where one has none."""
    left, right = iter(one.items()), iter(other.items())
    end = (None, ABSENT)
    (key, value), (key2, value2) = next(left, end), next(right, end)
    while key is not None or key2 is not None:
        if key2 is None or (key is not None and key < key2):
            yield key, value, ABSENT
            key, value = next(left, end)
        elif key is None or key2 < key:
            yield key2, ABSENT, value2
            key2, value2 = next(right, end)
        else:
            yield key, value, value2
            (key, value), (key2, value2) = next(left, end), next(right, end)


def missing_of_whole(
    there: Mapping[str, Any],
    whole: Mapping[str, Any],
    left_out: Mapping[str, Collection[bytes]],
) -> dict[str, Waiting]:
    """What the tables ``there`` need to be as in ``whole``.

    ``left_out`` has the keys of which ``whole`` says nothing. Raises
    :class:`NotEarlierError` when a file is there that did not become ``whole``.
    """
    about, ours = there[META], whole[META]
    if about.get(SESSION) is not None or len(there[EVENTS]):
        for key, is_ours in (
            (SESSION, lambda one, own: one == own),
            (LAST_ACTIVE, lambda one, own: str(one or "") <= str(own or "")),
        ):
            if key not in left_out.get(META, ()):
                if not is_ours(about.get(key), ours.get(key)):
                    raise NotEarlierError(key.decode())
    missing = {}
    # Events tell first whether the file went on by itself.
    for name in sorted(whole, key=lambda name: name != EVENTS):
        skipped = frozenset(left_out.get(name, ()))
        rows, gone = {}, []
        for key, found, own in _side_by_side(there[name], whole[name]):
            if name == EVENTS and found is not ABSENT:
                if own is ABSENT or differ(found, own):
                    raise NotEarlierError(key.decode("utf-8", "replace"))
            if key in skipped:
                continue
            if own is ABSENT:
                gone.append(key)
            elif not _is_same(found, own):
                rows[key] = own
        missing[name] = Waiting(rows, gone)
    return missing


def _last_events(events: Any) -> list[Any]:
    """The last event of each creature."""
    last = {key.rpartition(b":e")[0]: key for key in events.keys()}
    return events.get_many(list(last.values()), None)


def event_id(event: Any) -> int:
    """The id of an event, 0 for anything else."""
    found = event.get("event_id") if isinstance(event, dict) else None
    return found if isinstance(found, int) else 0


def missing_of_recent(
    there: Mapping[str, Any],
    recent: Recent,
    last_id: int | None,
) -> dict[str, Waiting]:
    """What the tables ``there`` need of the ``recent`` commits.

    Raises :class:`NotEarlierError` when they lack something of earlier ones, or have
    events that this process does not know: ``last_id`` is the highest it gave.
    """
    newest = {name: recent.of(name) for name in there}
    for name, (key, value) in recent.before.items():
        if key in newest[name]:
            continue
        found = there[name].get(key, ABSENT)
        same = _is_same(found, value) if name != EVENTS else found is not ABSENT
        if not same or differ(found, value):
            raise NotEarlierError(f"an earlier row of {name} is not there")
    ours = newest[EVENTS]
    found = there[EVENTS].get_many(list(ours), None)
    if any(map(differ, found, ours.values())):
        raise NotEarlierError("other events are there")
    if last_id is not None:
        if any(event_id(event) > last_id for event in _last_events(there[EVENTS])):
            raise NotEarlierError("later events are there")
    return {
        name: Waiting(
            {key: value for key, value in rows.items() if value is not ABSENT},
            [key for key, value in rows.items() if value is ABSENT],
        )
        for name, rows in newest.items()
    }


__all__ = [
    "ABSENT",
    "EVENTS",
    "LAST_ACTIVE",
    "META",
    "NotEarlierError",
    "Recent",
    "Rows",
    "Waiting",
    "differ",
    "event_id",
    "missing_of_recent",
    "missing_of_whole",
]
