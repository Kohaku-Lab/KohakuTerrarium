"""A KVault table whose values pass through a codec on the way in and out."""

from collections.abc import Callable, Iterator
from typing import Any

Encode = Callable[[Any], Any]
DecodeMany = Callable[[list[Any]], list[Any]]
_OWN = frozenset({"raw", "_encode", "_decode_many"})


class CodedTable:
    """Wrap ``raw`` so every written value is encoded and every read value decoded.

    Everything that does not carry a value (keys, cache, flush, close) is the
    wrapped table's own.
    """

    def __init__(self, raw: Any, *, encode: Encode, decode_many: DecodeMany) -> None:
        self.raw = raw
        self._encode = encode
        self._decode_many = decode_many

    def __getattr__(self, name: str) -> Any:
        return getattr(self.raw, name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in _OWN:
            object.__setattr__(self, name, value)
        else:
            setattr(self.raw, name, value)

    def __delattr__(self, name: str) -> None:
        if name in _OWN:
            object.__delattr__(self, name)
        else:
            delattr(self.raw, name)

    def __contains__(self, key: Any) -> bool:
        return key in self.raw

    def __len__(self) -> int:
        return len(self.raw)

    def __iter__(self) -> Iterator[Any]:
        return iter(self.raw)

    def __delitem__(self, key: Any) -> None:
        del self.raw[key]

    def __getitem__(self, key: Any) -> Any:
        return self._decode_many([self.raw[key]])[0]

    def __setitem__(self, key: Any, value: Any) -> None:
        self.raw[key] = self._encode(value)

    def get(self, key: Any, default: Any = None) -> Any:
        value = self.raw.get(key, default)
        return value if value is default else self._decode_many([value])[0]

    def get_many(self, keys: list | tuple, default: Any = None) -> list[Any]:
        values = self.raw.get_many(keys, default)
        present = [i for i, value in enumerate(values) if value is not default]
        decoded = self._decode_many([values[i] for i in present])
        out = list(values)
        for i, value in zip(present, decoded):
            out[i] = value
        return out

    def items(self, *args: Any, **kwargs: Any) -> Iterator[tuple[Any, Any]]:
        for key, value in self.raw.items(*args, **kwargs):
            yield key, self._decode_many([value])[0]

    def values(self, *args: Any, **kwargs: Any) -> Iterator[Any]:
        for value in self.raw.values(*args, **kwargs):
            yield self._decode_many([value])[0]

    def pop(self, key: Any, *default: Any) -> Any:
        value = self.raw.pop(key, *default)
        if default and value is default[0]:
            return value
        return self._decode_many([value])[0]

    def put(self, key: Any, value: Any) -> None:
        self.raw.put(key, self._encode(value))

    def put_many(self, items: list | tuple) -> None:
        self.raw.put_many([(key, self._encode(value)) for key, value in items])

    def setdefault(self, key: Any, default: Any = None) -> Any:
        if key in self.raw:
            return self[key]
        self[key] = default
        return default

    def update(self, other: Any = (), **kwargs: Any) -> None:
        self.put_many(list(dict(other, **kwargs).items()))
