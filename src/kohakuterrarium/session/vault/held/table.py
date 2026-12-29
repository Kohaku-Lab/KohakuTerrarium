"""A table of a session file whose rows wait in memory, and what waits of it."""

from collections.abc import Iterator, Mapping
from functools import partial
from typing import TYPE_CHECKING, Any

from kohakuterrarium.session.vault.lenient import is_no_room
from kohakuterrarium.session.vault.states import ABSENT, Rows, Waiting
from kohakuterrarium.session.vault.unopened import UnopenedTable
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.session.vault.held.writes import HeldWrites

logger = get_logger(__name__)


class Group:
    """Rows that belong together; while it is ``open`` more of them follow.

    One that ``replaced`` a row of others before it was written keeps all rows from
    being committed: those written after that row would be in the file without it.
    """

    __slots__ = ("open", "replaced")

    def __init__(self) -> None:
        self.open = True
        self.replaced = False


def _key(key: Any) -> bytes:
    return key.encode() if isinstance(key, str) else bytes(key)


class HeldTable:
    """A KVault table whose writes wait in memory until ``HeldWrites`` commits them.

    Reads through this table see what waits.
    """

    def __init__(
        self, raw: Any, writes: "HeldWrites", name: str, *, buffers: bool = False
    ) -> None:
        self.raw = raw
        self.name = name
        # Whether no table after it may be written while it cannot be.
        self.leads = False
        # Whether its rows wait until something else has them committed.
        self.buffers = buffers
        self._writes = writes
        # The open groups that rows in memory belong to, and the keys of the others.
        self._groups: dict[bytes, Group] = {}
        self._ready: set[bytes] = set()
        self._hold()

    def _hold(self) -> None:
        """Have the library keep what waits until ``write``."""
        self._held = self.raw.lock_cache()
        self._held.__enter__()

    def release(self) -> None:
        """Let the library write what waits when the file is closed."""
        held, self._held = self._held, None
        if held is not None:
            held.__exit__(None, None, None)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.raw, name)

    # Writing

    def __setitem__(self, key: Any, value: Any) -> None:
        self.put(key, value)

    def put(self, key: Any, value: Any) -> None:
        self.put_many([(key, value)])

    def put_many(self, items: list | tuple) -> None:
        self._writes.change(
            self, [_key(key) for key, _ in items], partial(self._put_from, items)
        )
        self._wrote()

    def _put_from(self, items: list | tuple, start: int) -> int:
        """Put ``items`` from ``start`` on; up to where there was room for them."""
        for at in range(start, len(items)):
            try:
                self.raw.put(*items[at])
            except Exception as error:
                if at == start or not is_no_room(error):
                    raise
                return at
        return len(items)

    def _delete(self, key: Any, start: int) -> int:
        self.raw.delete(key)
        return start + 1

    def belong(self, keys: list[bytes], group: Group | None) -> None:
        """The rows ``keys`` were written as part of ``group``, or by themselves."""
        if group is None:
            self._ready.update(keys)
            for key in keys:
                self._groups.pop(key, None)
        else:
            self._ready.difference_update(keys)
            self._groups.update(dict.fromkeys(keys, group))

    def has_ready(self, keys: list[bytes]) -> bool:
        """Whether one of ``keys`` waits and belongs to no open group."""
        # Only with one of these is it worth asking the table what waits.
        if self._ready.isdisjoint(keys) and not any(map(self._has_ended, keys)):
            return False
        return not set(self.ready()).isdisjoint(keys)

    def _has_ended(self, key: bytes) -> bool:
        """Whether ``key`` was written by a group that is not open any more."""
        group = self._groups.get(key)
        return group is not None and not group.open

    def waits(self) -> bool:
        """Whether an open group has replaced a row here that was not written."""
        return any(group.open and group.replaced for group in self._groups.values())

    def update(self, other: Any = (), **kwargs: Any) -> None:
        self.put_many(list(dict(other, **kwargs).items()))

    def delete(self, key: Any) -> bool:
        found = key in self
        if found:
            self._writes.change(self, [_key(key)], partial(self._delete, key))
            self._wrote()
        return found

    def ready(self) -> list[bytes]:
        """The keys of what waits, without that of open groups."""
        groups = self._groups
        for key in [key for key, group in groups.items() if not group.open]:
            del groups[key]
        ready = [key for key in self.raw.waiting_keys() if key not in groups]
        self._ready = set(ready)
        return ready

    def write(self) -> Rows:
        """Write what is ready, in the open batch, and return it."""
        if not (keys := self.ready()):
            return []
        rows = list(zip(keys, self.raw.get_many(keys, ABSENT), strict=True))
        for key, value in rows:
            if value is ABSENT:
                self.raw.delete(key)
        self.raw.put_many([row for row in rows if row[1] is not ABSENT])
        return rows

    def __delitem__(self, key: Any) -> None:
        if not self.delete(key):
            raise KeyError(key)

    def _wrote(self) -> None:
        if not self.buffers:
            self._writes.wrote()

    def stand_aside(self) -> None:
        """Let go of the opened table; what waits stays readable and can be added to."""
        waiting = self.left()
        self._held = None
        self.raw = UnopenedTable(waiting.rows, waiting.gone)

    def left(self) -> Waiting:
        """What is in memory only; the file is not asked."""
        rows: dict[bytes, Any] = {}
        gone: list[bytes] = []
        for key in self.raw.waiting_keys():
            try:
                value = self.raw.get(key, ABSENT)
            except Exception as error:
                # One that was written in this moment is in the file.
                logger.warning("Row not in memory", table=self.name, error=str(error))
                continue
            if value is ABSENT:
                gone.append(key)
            else:
                rows[key] = value
        return Waiting(rows, gone)

    def put_back(self, waiting: Waiting) -> None:
        """Take what another handle of the file had in memory only."""
        if waiting.rows:
            self.put_many(list(waiting.rows.items()))
        for key in waiting.gone:
            self.delete(key)

    def wait_for(self, rows: Mapping[bytes, Any]) -> None:
        """Have ``rows`` of earlier commits wait too, beneath what waits already."""
        aside = self.raw
        newer = set(aside.waiting_keys())
        for key, value in rows.items():
            if key in newer:
                continue
            if value is ABSENT:
                aside.delete(key)
            else:
                aside.put(key, value)

    def open_again(self, raw: Any, missing: Waiting | None = None) -> None:
        """Go on with ``raw``, a newly opened table, and what waits.

        ``missing`` is what the file lacks beneath that, or has too much.
        """
        aside = self.raw
        if missing is not None:
            newer = set(aside.waiting_keys())
            for key, value in missing.rows.items():
                if key not in newer:
                    raw.put(key, value)
            for key in missing.gone:
                if key not in newer:
                    raw.delete(key)
        for key, value in aside.rows.items():
            raw.put(key, value)
        for key in aside.gone:
            raw.delete(key)
        self.raw = raw
        self._hold()
        aside.opened(raw)

    def flush_cache(self) -> int:
        """Commit what waits in all tables; while the file refuses it goes on waiting."""
        if not self._writes.holding:
            self._writes.commit_or_hold()
        return 0

    # Reading

    def _reach(self, *keys: Any) -> None:
        """Raise when a row, or all of them, would have to come from a file that is away."""
        self._writes.look_first()
        if (away := self._writes.away) is None:
            return
        if not keys or not set(map(_key, keys)).issubset(self.raw.waiting_keys()):
            raise away.with_traceback(None)

    def __contains__(self, key: Any) -> bool:
        self._reach(key)
        return key in self.raw

    def __len__(self) -> int:
        self._reach()
        return len(self.raw)

    def __iter__(self) -> Iterator[Any]:
        return self.keys()

    def __getitem__(self, key: Any) -> Any:
        self._reach(key)
        return self.raw[key]

    def get(self, key: Any, default: Any = None) -> Any:
        self._reach(key)
        return self.raw.get(key, default)

    def get_many(self, keys: list | tuple, default: Any = None) -> list[Any]:
        if keys:
            self._reach(*keys)
        return self.raw.get_many(keys, default)

    def keys(self, *args: Any, **kwargs: Any) -> Iterator[Any]:
        self._reach()
        return self.raw.keys(*args, **kwargs)

    def items(self, *args: Any, **kwargs: Any) -> Iterator[tuple[Any, Any]]:
        self._reach()
        return self.raw.items(*args, **kwargs)

    def values(self, *args: Any, **kwargs: Any) -> Iterator[Any]:
        self._reach()
        return self.raw.values(*args, **kwargs)

    def pop(self, key: Any, *default: Any) -> Any:
        value = self.get(key, ABSENT)
        if value is ABSENT:
            if default:
                return default[0]
            raise KeyError(key)
        self.delete(key)
        return value

    def setdefault(self, key: Any, default: Any = None) -> Any:
        value = self.get(key, ABSENT)
        if value is ABSENT:
            self[key] = value = default
        return value
