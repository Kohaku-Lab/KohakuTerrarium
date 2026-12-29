"""Reads of a session table that go on past rows whose content is damaged."""

from collections.abc import Iterator
from typing import Any

from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# The storage library loads numpy, which a command that only looks does not need.
_errors = deferred_module("kohakuvault.errors")

# What a packed value starts with; one read back like this has lost its content.
_PACKED = b"\x89K\x01"
_SQLITE = "SQLite error"
_TOO_LARGE = "too big"
_NO_ROOM = "cache is full"
_BROKEN_FILE = ("malformed", "not a database")
_OWN = frozenset({"raw", "damaged"})
_ABSENT = object()
_CHUNK = 256


def is_damage(error: BaseException) -> bool:
    """Whether a read failed for what the file holds, not for its use just now."""
    passing = (
        _errors.BatchFailed,
        _errors.DatabaseBusy,
        _errors.IoError,
        _errors.NotFound,
    )
    if not isinstance(error, _errors.KohakuVaultError) or isinstance(error, passing):
        return False
    text = str(error)
    return (
        isinstance(error, _errors.InvalidArgument)
        or _SQLITE not in text
        or any(sign in text for sign in _BROKEN_FILE)
    )


def is_file_damage(error: BaseException) -> bool:
    """Whether a read failed because the file as a whole is damaged, not one row."""
    return is_damage(error) and any(sign in str(error) for sign in _BROKEN_FILE)


def is_in_use(error: BaseException) -> bool:
    """Whether something failed because another program has the file locked."""
    return isinstance(error, _errors.DatabaseBusy)


def is_no_room(error: BaseException) -> bool:
    """Whether a table takes no row because so many wait in memory."""
    return is_in_use(error) and _NO_ROOM in str(error)


def is_busy(error: BaseException) -> bool:
    """Whether something failed because another program uses the file, or may."""
    # SQLite says the second of a file whose locks it cannot take at all.
    return is_in_use(error) or "locking protocol" in str(error)


def cannot_write(error: BaseException) -> bool:
    """Whether a write failed for its file, not for what was to be written."""
    if isinstance(error, (_errors.InvalidArgument, _errors.NotFound)):
        return False
    failed = isinstance(error, (_errors.KohakuVaultError, OSError))
    return failed and _TOO_LARGE not in str(error)


def is_damaged_value(value: Any) -> bool:
    """Whether a value came back as the bytes of a packed value cut short."""
    return isinstance(value, bytes) and value.startswith(_PACKED)


def _name(key: Any) -> Any:
    return key.decode("utf-8", "replace") if isinstance(key, bytes) else key


class LenientTable:
    """A KVault table in which a damaged row reads like an absent one.

    ``damaged`` has the keys of the rows that could not be read so far. Writing
    a key again heals it.
    """

    def __init__(self, raw: Any) -> None:
        self.raw = raw
        self.damaged: set[Any] = set()

    def __getattr__(self, name: str) -> Any:
        return getattr(self.raw, name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in _OWN:
            object.__setattr__(self, name, value)
        else:
            setattr(self.raw, name, value)

    def __delattr__(self, name: str) -> None:
        delattr(self.raw, name)

    def _read(self, key: Any, default: Any) -> Any:
        try:
            value = self.raw.get(key, default)
        except Exception as error:
            if not is_damage(error):
                raise
            return self._lost(key, default, str(error))
        if value is not default and is_damaged_value(value):
            return self._lost(key, default, "cut short")
        return value

    def _lost(self, key: Any, default: Any, problem: str) -> Any:
        name = _name(key)
        if name not in self.damaged:
            self.damaged.add(name)
            logger.warning("Damaged session row skipped", key=name, error=problem)
        return default

    def __contains__(self, key: Any) -> bool:
        return key in self.raw

    def __len__(self) -> int:
        return len(self.raw)

    def __iter__(self) -> Iterator[Any]:
        return iter(self.raw)

    def __delitem__(self, key: Any) -> None:
        self.delete(key)

    def __setitem__(self, key: Any, value: Any) -> None:
        self.raw[key] = value
        self._healed(key)

    def _healed(self, *keys: Any) -> None:
        if self.damaged:
            self.damaged.difference_update(map(_name, keys))

    def put(self, key: Any, value: Any, *args: Any, **kwargs: Any) -> None:
        self.raw.put(key, value, *args, **kwargs)
        self._healed(key)

    def put_many(self, items: list | tuple) -> None:
        self.raw.put_many(items)
        self._healed(*(key for key, _ in items))

    def update(self, other: Any = (), **kwargs: Any) -> None:
        rows = dict(other, **kwargs)
        self.raw.update(rows)
        self._healed(*rows)

    def delete(self, key: Any) -> Any:
        found = self.raw.delete(key)
        self._healed(key)
        return found

    def __getitem__(self, key: Any) -> Any:
        value = self._read(key, _ABSENT)
        if value is _ABSENT:
            raise KeyError(key)
        return value

    def get(self, key: Any, default: Any = None) -> Any:
        return self._read(key, default)

    def get_many(self, keys: list | tuple, default: Any = None) -> list[Any]:
        try:
            values = self.raw.get_many(keys, default)
        except Exception as error:
            if not is_damage(error):
                raise
            return [self._read(key, default) for key in keys]
        return [
            self._lost(key, default, "cut short") if is_damaged_value(value) else value
            for key, value in zip(keys, values)
        ]

    def items(self, *args: Any, **kwargs: Any) -> Iterator[tuple[Any, Any]]:
        keys = list(self.raw.keys(*args, **kwargs))
        for start in range(0, len(keys), _CHUNK):
            chunk = keys[start : start + _CHUNK]
            for key, value in zip(chunk, self.get_many(chunk, _ABSENT)):
                if value is not _ABSENT:
                    yield key, value

    def values(self, *args: Any, **kwargs: Any) -> Iterator[Any]:
        for _, value in self.items(*args, **kwargs):
            yield value

    def pop(self, key: Any, *default: Any) -> Any:
        value = self._read(key, _ABSENT)
        if key in self.raw:
            self.delete(key)
        if value is not _ABSENT:
            return value
        if default:
            return default[0]
        raise KeyError(key)

    def setdefault(self, key: Any, default: Any = None) -> Any:
        value = self._read(key, _ABSENT)
        if value is _ABSENT:
            self[key] = value = default
        return value
