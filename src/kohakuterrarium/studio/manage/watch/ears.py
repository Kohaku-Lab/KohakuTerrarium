"""Who in an engine hears of the sessions on other machines."""

from collections.abc import Collection
from typing import Any, Protocol
from weakref import WeakKeyDictionary

from kohakuterrarium.session.files import lasting_path


class Ear(Protocol):
    def heard_elsewhere(self, paths: Collection[str] | None, *, began: bool) -> None:
        """A turn began, or something else happened, in the sessions of these files.

        None stands for all: a machine is back, whatever it still runs.
        """


_ears: "WeakKeyDictionary[Any, list[Ear]]" = WeakKeyDictionary()


def add_ear(engine: Any, ear: Ear) -> None:
    _ears.setdefault(engine, []).append(ear)


def remove_ear(engine: Any, ear: Ear) -> None:
    known = _ears.get(engine, [])
    if ear in known:
        known.remove(ear)


def tell_ears(engine: Any, paths: Collection[str] | None, *, began: bool) -> None:
    lasting = None if paths is None else [lasting_path(path) for path in paths]
    for ear in list(_ears.get(engine, ())):
        ear.heard_elsewhere(lasting, began=began)


__all__ = ["Ear", "add_ear", "remove_ear", "tell_ears"]
