"""A table whose rows of one record name are also the first rows of another."""

from collections.abc import Iterable, Iterator
from typing import Any

from kohakuterrarium.session.vault.io import key_text, read_values

_OWN = frozenset({"raw"})


class InheritingTable:
    """Wrap ``raw`` so that some keys without a row of their own show another's.

    A subclass says which. Such a key is found by itself and by a prefix that names
    whose rows are wanted; a walk over the whole table meets every row once, under the
    name it was written for. A row that is only shown is neither changed nor deleted.
    """

    def __init__(self, raw: Any) -> None:
        self.raw = raw

    def _source(self, key: str) -> tuple[str, str] | None:
        """The key whose row stands behind ``key`` and whose it is, if another's does."""
        raise NotImplementedError

    def _shown_under(self, prefix: str) -> list[str]:
        """The keys under ``prefix`` that show a row of another name."""
        raise NotImplementedError

    def stored_at(self, key: str) -> str:
        """The key under which the row that ``key`` shows is stored."""
        source = self._source(key)
        return key if source is None else source[0]

    def _as_shown(self, value: Any, owner: str) -> Any:
        """``value`` of ``owner`` as the one that inherits it reads it."""
        return value

    def __getattr__(self, name: str) -> Any:
        return getattr(self.raw, name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in _OWN:
            object.__setattr__(self, name, value)
        else:
            setattr(self.raw, name, value)

    def keys(
        self,
        prefix: str | bytes | None = None,
        limit: int | None = None,
        batch_size: int = 1000,
    ) -> Iterator[Any]:
        shown = [] if prefix is None else self._shown_under(key_text(prefix))
        if not shown:
            return iter(
                self.raw.keys(prefix=prefix, limit=limit, batch_size=batch_size)
            )
        own = map(key_text, self.raw.keys(prefix=prefix, batch_size=batch_size))
        found = sorted({*shown, *own}, key=str.encode)
        return iter(found if limit is None else found[:limit])

    def __iter__(self) -> Iterator[Any]:
        return self.keys()

    def __len__(self) -> int:
        return len(self.raw)

    def __contains__(self, key: Any) -> bool:
        source = self._source(key_text(key))
        return (key if source is None else source[0]) in self.raw

    def exists(self, key: Any) -> bool:
        return key in self

    def __getitem__(self, key: Any) -> Any:
        source = self._source(key_text(key))
        if source is None:
            return self.raw[key]
        return self._as_shown(self.raw[source[0]], source[1])

    def get(self, key: Any, default: Any = None) -> Any:
        source = self._source(key_text(key))
        if source is None:
            return self.raw.get(key, default)
        value = self.raw.get(source[0], default)
        return value if value is default else self._as_shown(value, source[1])

    def get_many(self, keys: list | tuple, default: Any = None) -> list[Any]:
        sources = [self._source(key_text(key)) for key in keys]
        wanted = [
            key if source is None else source[0] for key, source in zip(keys, sources)
        ]
        return [
            (
                value
                if source is None or value is default
                else self._as_shown(value, source[1])
            )
            for value, source in zip(self.raw.get_many(wanted, default), sources)
        ]

    def items(self, *args: Any, **kwargs: Any) -> Iterator[tuple[Any, Any]]:
        yield from read_values(self, list(self.keys(*args, **kwargs)), strict=True)

    def values(self, *args: Any, **kwargs: Any) -> Iterator[Any]:
        for _, value in self.items(*args, **kwargs):
            yield value

    def _own_key(self, key: Any) -> Any:
        if self._source(key_text(key)) is not None:
            raise KeyError(f"{key_text(key)!r} shows a row of another creature")
        return key

    def __setitem__(self, key: Any, value: Any) -> None:
        self.raw[self._own_key(key)] = value

    def put(self, key: Any, value: Any) -> None:
        self.raw.put(self._own_key(key), value)

    def put_many(self, items: Iterable[tuple[Any, Any]]) -> None:
        self.raw.put_many([(self._own_key(key), value) for key, value in items])

    def __delitem__(self, key: Any) -> None:
        del self.raw[self._own_key(key)]

    def delete(self, key: Any) -> Any:
        return self.raw.delete(self._own_key(key))


__all__ = ["InheritingTable"]
