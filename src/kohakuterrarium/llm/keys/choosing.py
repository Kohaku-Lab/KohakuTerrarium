"""Which key of a provider is used now, and which one after a refusal."""

import time
from collections.abc import Collection

from kohakuterrarium.llm.keys.states import LIMITED, state_of
from kohakuterrarium.llm.profiles.secret_store import ApiKey, KeyList


def in_order(found: KeyList, wanted: str = "") -> list[ApiKey]:
    """The keys as they are used: the one with the id or the name ``wanted`` first."""
    chosen = key_named(found, wanted)
    if chosen is None:
        return list(found.keys)
    return [chosen, *(key for key in found.keys if key is not chosen)]


def key_named(found: KeyList, wanted: str) -> ApiKey | None:
    """The key with the id ``wanted``, else the first with that name."""
    if not wanted:
        return None
    by_id = (key for key in found.keys if key.id == wanted)
    by_name = (key for key in found.keys if key.name == wanted)
    return next(by_id, None) or next(by_name, None)


def first_usable(found: KeyList, wanted: str = "", now: float | None = None) -> ApiKey:
    """The key to ask with now.

    When none may be asked it is the one that rests the shortest time, and the first
    one when none rests.
    """
    now = time.time() if now is None else now
    keys = in_order(found, wanted)
    if not found.rotate:
        return keys[0]
    states = [(key, state_of(found.provider, key, now)) for key in keys]
    for key, state in states:
        if state is None:
            return key
    resting = [
        (state.until, at) for at, (_, state) in enumerate(states) if _rests(state)
    ]
    return keys[min(resting)[1]] if resting else keys[0]


def next_usable(
    found: KeyList, wanted: str, tried: Collection[str], now: float | None = None
) -> ApiKey | None:
    """The key that takes over in a request that was refused with the ids ``tried``.

    While none rests, one that was spent or wrong before this request is asked too: the
    user may have paid meanwhile.
    """
    if not found.rotate:
        return None
    now = time.time() if now is None else now
    left = [key for key in in_order(found, wanted) if key.id not in tried]
    states = {key.id: state_of(found.provider, key, now) for key in found.keys}
    for key in left:
        if states[key.id] is None:
            return key
    if any(map(_rests, states.values())):
        return None
    return left[0] if left else None


def returns_at(found: KeyList, now: float | None = None) -> float | None:
    """When the first of the keys that rest may be asked again; None when none rests."""
    if not found.rotate or len(found.keys) < 2:
        return None
    now = time.time() if now is None else now
    states = (state_of(found.provider, key, now) for key in found.keys)
    return min((state.until for state in states if _rests(state)), default=None)


def _rests(state: object) -> bool:
    return getattr(state, "kind", None) == LIMITED


__all__ = ["first_usable", "in_order", "key_named", "next_usable", "returns_at"]
