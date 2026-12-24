"""A session table that tells which of its rows were written."""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.session.vault.lenient import LenientTable


class WatchedTable(LenientTable):
    """A :class:`LenientTable` that calls ``told`` with the keys of each write or deletion."""

    def __init__(self, raw: Any, told: Callable[[tuple[Any, ...]], None]) -> None:
        super().__init__(raw)
        object.__setattr__(self, "_told", told)

    def _healed(self, *keys: Any) -> None:
        super()._healed(*keys)
        self._told(keys)


__all__ = ["WatchedTable"]
