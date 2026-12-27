"""The order the user gave the creatures and the channels of a session.

It is kept in the metadata of the session: creatures by their ids, channels by their
names. Who is not in it stands behind the others, and who is gone is passed over.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any, TypeVar

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

ORDER_KEY = "own_order"
KINDS = ("creatures", "channels")

Order = dict[str, list[str]]
Row = TypeVar("Row")


def order_in(meta: Any) -> Order:
    """The order that the metadata of a session has; empty lists without one."""
    return joined_order([meta.get(ORDER_KEY)])


def write_order(meta: Any, changes: Mapping[str, Sequence[str]]) -> Order:
    """Keep ``changes`` in the metadata of a session; a kind they do not name stays."""
    now = order_in(meta) | joined_order([changes], kinds=changes.keys() & {*KINDS})
    meta[ORDER_KEY] = now
    return now


def saved_order(engine: Any, graph_id: str) -> Order:
    """The order in the file of a running session, as it was written."""
    store = engine._session_stores.get(graph_id)
    try:
        return order_in({} if store is None else store.meta)
    except Exception as exc:  # noqa: BLE001 - the lists are there without it
        logger.debug("session order unreadable", session_id=graph_id, error=str(exc))
        return order_in({})


def joined_order(orders: Iterable[Any], kinds: Iterable[str] = KINDS) -> Order:
    """One order of several: the first, then what only the later ones name."""
    said = [one for one in orders if isinstance(one, Mapping)]
    return {
        kind: list(
            dict.fromkeys(str(name) for one in said for name in one.get(kind) or ())
        )
        for kind in kinds
    }


def order_of_copy(order: Mapping[str, Sequence[str]], ids: Mapping[str, str]) -> Order:
    """The order in a copy of the session, whose creatures have other ``ids``."""
    known = joined_order([order])
    return {**known, "creatures": [ids.get(one, one) for one in known["creatures"]]}


def in_order(
    rows: Iterable[Row], order: Sequence[str], called: Callable[[Row], Sequence[str]]
) -> list[Row]:
    """``rows`` as ``order`` has them, the others behind in the order they have.

    ``called`` gives the name of a row, and those it had before.
    """
    known, others = _sorted(rows, order, called)
    return [*known, *others]


def order_now(
    order: Mapping[str, Sequence[str]],
    creatures: Iterable[Mapping[str, Any]],
    channels: Iterable[Mapping[str, Any]],
) -> Order:
    """``order`` with the names that these rows of a session go by now."""
    found = {
        "creatures": (creatures, creature_called),
        "channels": (channels, _channel_called),
    }
    return {
        kind: [
            called(row)[0] for row in _sorted(rows, order.get(kind) or (), called)[0]
        ]
        for kind, (rows, called) in found.items()
    }


def creature_called(row: Mapping[str, Any]) -> list[str]:
    """The id of a creature, and those it had in earlier runs."""
    return [row.get("creature_id") or "", *(row.get("former_ids") or ())]


def _channel_called(row: Mapping[str, Any]) -> list[str]:
    return [row.get("name") or "", *(row.get("former_names") or ())]


def _sorted(
    rows: Iterable[Row], order: Sequence[str], called: Callable[[Row], Sequence[str]]
) -> tuple[list[Row], list[Row]]:
    """The rows that ``order`` names, as it has them, and the others."""
    rows, place = list(rows), {name: at for at, name in enumerate(order)}
    taken = {called(row)[0] for row in rows}
    known: list[tuple[int, Row]] = []
    others: list[Row] = []
    for row in rows:
        now, *before = called(row)
        # A name that another one goes by now is no longer that of this one.
        names = [now] if now in place else [one for one in before if one not in taken]
        places = [place[one] for one in names if one in place]
        if places:
            known.append((min(places), row))
        else:
            others.append(row)
    known.sort(key=lambda one: one[0])
    return [row for _, row in known], others


__all__ = [
    "ORDER_KEY",
    "Order",
    "creature_called",
    "in_order",
    "joined_order",
    "order_in",
    "order_now",
    "order_of_copy",
    "saved_order",
    "write_order",
]
