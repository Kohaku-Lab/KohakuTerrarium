"""Messages that already arrived, so one that is sent again counts once."""

from collections import OrderedDict
from collections.abc import Hashable, Iterator
from contextlib import contextmanager

REMEMBERED = 4096


class SeenMessages:
    """The keys of the last messages that were taken in."""

    def __init__(self, remembered: int = REMEMBERED) -> None:
        self._keys: OrderedDict[Hashable, None] = OrderedDict()
        self._remembered = remembered

    def __contains__(self, key: Hashable) -> bool:
        return key in self._keys

    @contextmanager
    def taking(self, key: Hashable) -> Iterator[None]:
        """Count ``key`` as arrived, unless taking the message in fails."""
        self._keys[key] = None
        if len(self._keys) > self._remembered:
            self._keys.popitem(last=False)
        try:
            yield
        except BaseException:
            self._keys.pop(key, None)
            raise


__all__ = ["SeenMessages"]
