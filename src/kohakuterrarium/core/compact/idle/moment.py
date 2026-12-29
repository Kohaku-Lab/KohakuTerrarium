"""When a compaction while idle begins, counted back from the end of the cache."""

from kohakuterrarium.core.compact.from_cache import AGAIN_S, LATEST_S

# It begins no later than this before the end.
LEAST_S = 60.0
# How fast a conversation is counted here and read by a provider under load, in
# tokens per second.
_READS = 8000
# Somebody who comes back within the other part of the cache's life paid for nothing.
_LARGEST_PART = 1 / 5


def lead(lasts: float, tokens: int, waited: float | None = None) -> float:
    """So many seconds before the end of a cache of ``lasts`` seconds it begins.

    There is time for two tries at a request of ``tokens``. ``waited`` is how long the
    model took to begin its answer to the last one.
    """
    one_try = max(tokens / _READS, waited or 0.0)
    needed = LATEST_S + AGAIN_S + 2 * one_try
    return min(max(needed, LEAST_S), lasts * _LARGEST_PART)


__all__ = ["LEAST_S", "lead"]
