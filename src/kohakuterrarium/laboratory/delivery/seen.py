"""Messages that already arrived, so one that is sent again counts once."""

from collections import OrderedDict
from collections.abc import Collection, Hashable, Iterator
from contextlib import contextmanager

REMEMBERED = 4096


class SeenMessages:
    """The keys of the last messages that were taken in, and who had each."""

    def __init__(self, remembered: int = REMEMBERED) -> None:
        self._keys: OrderedDict[Hashable, set[Hashable]] = OrderedDict()
        self._remembered = remembered

    def __contains__(self, key: Hashable) -> bool:
        return key in self._keys

    def had_by(self, key: Hashable) -> frozenset[Hashable]:
        """Those that a message was taken in for."""
        return frozenset(self._keys.get(key, ()))

    @contextmanager
    def taking(self, key: Hashable, who: Collection[Hashable] = ()) -> Iterator[None]:
        """Count ``key`` as arrived for ``who``, unless taking the message in fails."""
        had = self._keys.setdefault(key, set())
        new = set(who) - had
        had |= new
        if len(self._keys) > self._remembered:
            self._keys.popitem(last=False)
        try:
            yield
        except BaseException:
            had -= new
            if not had:
                self._keys.pop(key, None)
            raise


__all__ = ["SeenMessages"]
