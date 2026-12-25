"""Which graphs of a machine hear a channel of a graph on another machine.

Machines subscribe to each other once for a channel of a graph; several graphs of the
machine that hears may share that subscription.
"""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.terrarium.multi_node.record import Subscription, record_of


def hearing(service: Any, key: Subscription) -> frozenset[str]:
    """The graphs that hear by a subscription, or will once the machines are there."""
    nobody: frozenset[str] = frozenset()
    waiting = record_of(service).subscriptions
    return service._cross_subs.get(key, nobody) | waiting.get(key, nobody)


def note_hearing(service: Any, key: Subscription, graph_id: str) -> None:
    """Know that a graph hears by a subscription; a new one waits for its machines."""
    now, waiting = service._cross_subs, record_of(service).subscriptions
    held = now if key in now else waiting
    held[key] = held.get(key, frozenset()) | {graph_id}


def stop_hearing(service: Any, key: Subscription, graph_id: str | None) -> None:
    """Forget that a graph hears by a subscription, None: that anyone does."""
    for held in (service._cross_subs, record_of(service).subscriptions):
        graphs = held.pop(key, frozenset())
        if graph_id is not None and (left := graphs - {graph_id}):
            held[key] = left


def forget_hearing(service: Any, gone: Iterable[str]) -> None:
    """Forget what graphs that are gone heard, and what others heard of them."""
    gone = set(gone)
    for held in (
        getattr(service, "_cross_subs", None) or {},
        record_of(service).subscriptions,
    ):
        for key, graphs in list(held.items()):
            if key[2] not in gone and (left := graphs - gone):
                held[key] = left
            else:
                del held[key]


__all__ = ["forget_hearing", "hearing", "note_hearing", "stop_hearing"]
