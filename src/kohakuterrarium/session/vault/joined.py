"""A table whose rows of several record names appear under one of them."""

from bisect import bisect_left
from collections.abc import Iterable, Iterator
from itertools import islice, takewhile
from typing import Any

from kohakuterrarium.session.vault.io import key_text, read_values

_OWN = frozenset({"raw", "_stored", "_hidden", "_names"})


class JoinedTable:
    """Wrap ``raw`` so the rows in ``stored`` answer to another key.

    ``stored`` maps each visible key to the key its row is stored under; a
    stored key that is not visible itself is absent. Every other row, and
    everything that does not take a key, is the wrapped table's own.
    """

    def __init__(self, raw: Any, stored: dict[str, str]) -> None:
        self.raw = raw
        self._stored = {k: v for k, v in stored.items() if k != v}
        self._hidden = set(self._stored.values()) - set(self._stored)
        self._names = sorted(self._stored)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.raw, name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in _OWN:
            object.__setattr__(self, name, value)
        else:
            setattr(self.raw, name, value)

    def __delattr__(self, name: str) -> None:
        delattr(self.raw, name)

    def _locate(self, key: Any) -> Any:
        """The stored key behind ``key``; ``KeyError`` for a row shown elsewhere."""
        text = key_text(key)
        if text in self._hidden:
            raise KeyError(text)
        return self._stored.get(text, key)

    def _present(self, key: Any) -> bool:
        return key_text(key) not in self._hidden

    def keys(
        self,
        prefix: str | bytes | None = None,
        limit: int | None = None,
        batch_size: int = 1000,
    ) -> Iterator[Any]:
        wanted = "" if prefix is None else key_text(prefix)
        own = {
            text
            for key in self.raw.keys(prefix=prefix, batch_size=batch_size)
            if (text := key_text(key)) not in self._hidden
        }
        shown = islice(self._names, bisect_left(self._names, wanted), None)
        own.update(takewhile(lambda key: key.startswith(wanted), shown))
        found = sorted(own, key=str.encode)
        return iter(found if limit is None else found[:limit])

    def __iter__(self) -> Iterator[Any]:
        return self.keys()

    def __len__(self) -> int:
        return sum(1 for _ in self.keys())

    def __contains__(self, key: Any) -> bool:
        return self._present(key) and self._locate(key) in self.raw

    def exists(self, key: Any) -> bool:
        return key in self

    def __getitem__(self, key: Any) -> Any:
        return self.raw[self._locate(key)]

    def __setitem__(self, key: Any, value: Any) -> None:
        self.raw[self._locate(key)] = value

    def __delitem__(self, key: Any) -> None:
        del self.raw[self._locate(key)]

    def delete(self, key: Any) -> Any:
        return self.raw.delete(self._locate(key))

    def get(self, key: Any, default: Any = None) -> Any:
        return (
            self.raw.get(self._locate(key), default) if self._present(key) else default
        )

    def get_many(self, keys: list | tuple, default: Any = None) -> list[Any]:
        shown = [i for i, key in enumerate(keys) if self._present(key)]
        found = self.raw.get_many([self._locate(keys[i]) for i in shown], default)
        out = [default] * len(keys)
        for i, value in zip(shown, found):
            out[i] = value
        return out

    def items(self, *args: Any, **kwargs: Any) -> Iterator[tuple[Any, Any]]:
        yield from read_values(self, list(self.keys(*args, **kwargs)), strict=True)

    def values(self, *args: Any, **kwargs: Any) -> Iterator[Any]:
        for _, value in self.items(*args, **kwargs):
            yield value

    def put(self, key: Any, value: Any) -> None:
        self.raw.put(self._locate(key), value)

    def put_many(self, items: Iterable[tuple[Any, Any]]) -> None:
        self.raw.put_many([(self._locate(key), value) for key, value in items])
