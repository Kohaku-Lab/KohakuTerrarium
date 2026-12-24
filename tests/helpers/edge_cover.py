"""Runs through a small state graph that together take every transition of it."""

from collections import deque
from collections.abc import Callable, Hashable, Mapping


def edge_cover(
    initial: Hashable, successors: Callable[..., Mapping[str, Hashable]]
) -> list[tuple[str, ...]]:
    """Return few action sequences from ``initial`` that take every reachable edge.

    Each run goes on to the nearest edge no run has taken yet, until none is left
    ahead of it.
    """
    taken: set[tuple[Hashable, str]] = set()
    runs = []
    while way := _to_new_edge(initial, successors, taken):
        state, run = initial, []
        while way:
            for action in way:
                taken.add((state, action))
                state = successors(state)[action]
            run += way
            way = _to_new_edge(state, successors, taken)
        runs.append(tuple(run))
    return runs


def _to_new_edge(start, successors, taken) -> list[str]:
    """Return the shortest way from ``start`` that ends with an edge not taken yet."""
    seen, pending = {start}, deque([(start, [])])
    while pending:
        state, way = pending.popleft()
        for action, target in successors(state).items():
            if (state, action) not in taken:
                return [*way, action]
            if target not in seen:
                seen.add(target)
                pending.append((target, [*way, action]))
    return []
