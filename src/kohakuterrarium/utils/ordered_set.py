"""A set that keeps the order its items were added in."""

from collections.abc import Iterable, Iterator, MutableSet
from typing import TypeVar

T = TypeVar("T")


class OrderedSet(MutableSet[T]):
    """Set of hashable items iterated in insertion order.

    Compares equal to any set with the same items, whatever their order.
    An item removed and added again goes to the end. A loop goes over the items there
    are when it begins, also while another thread adds or removes some.
    """

    def __init__(self, items: Iterable[T] = ()) -> None:
        self._items: dict[T, None] = dict.fromkeys(items)

    def __contains__(self, item: object) -> bool:
        return item in self._items

    def __iter__(self) -> Iterator[T]:
        return iter(list(self._items))

    def __len__(self) -> int:
        return len(self._items)

    def __repr__(self) -> str:
        return f"OrderedSet({list(self._items)!r})"

    def add(self, item: T) -> None:
        self._items[item] = None

    def discard(self, item: T) -> None:
        self._items.pop(item, None)

    def update(self, items: Iterable[T]) -> None:
        self._items.update(dict.fromkeys(items))

    def copy(self) -> "OrderedSet[T]":
        return OrderedSet(self._items)
