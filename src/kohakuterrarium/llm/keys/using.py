"""The keys of one provider as a conversation or a tool uses them.

:class:`ProviderKeys` gives the key to ask with, judges what a refusal means for it, and
tells once which keys were passed over. :func:`ask_with_keys` is for a service that is
asked without a provider of ``llm``.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable, Iterator
from typing import Any, TypeVar

from kohakuterrarium.llm.keys.choosing import (
    first_usable,
    in_order,
    key_named,
    next_usable,
    returns_at,
)
from kohakuterrarium.llm.keys.states import (
    LIMITED,
    SPENT,
    WRONG,
    note_refused,
    note_works,
    state_of,
)
from kohakuterrarium.llm.profiles.api_keys import (
    ApiKey,
    KeyList,
    has_several,
    key_list,
)
from kohakuterrarium.llm.recovery.errors import hide_secret
from kohakuterrarium.llm.recovery.outage import passing_fault, told_time
from kohakuterrarium.llm.recovery.refusal import refusal_kind

T = TypeVar("T")

# Why a chosen key is not used that is no longer there.
GONE = "gone"
# What a refusal of ``utils.refusal`` says about the key.
_MEANS = {"key": WRONG, "credit": SPENT, "limit": SPENT, "busy": LIMITED}
# A key that is limited again and again is told of once in this time.
_TOLD_AGAIN_S = 3600.0


def key_fault(exc: BaseException) -> tuple[str, float | None] | None:
    """What ``exc`` says about the key, and until when; None when it is not the key."""
    now, causes = time.time(), list(_causes(exc))
    for cause in causes:
        said = refusal_kind(cause)
        if (kind := _MEANS.get(said)) is None:
            continue
        # Without credit a time in the headers is that of another limit.
        lasts = said in ("key", "credit")
        times = () if lasts else (told_time(one, now) for one in causes)
        until = next(filter(None, times), None)
        # A lasting quota says no time and is no passing fault.
        if kind == LIMITED and until is None and passing_fault(cause, now) is None:
            kind = SPENT
        return kind, until
    return None


def _causes(exc: BaseException) -> Iterator[BaseException]:
    seen: list[BaseException] = []
    current: BaseException | None = exc
    while current is not None and current not in seen:
        seen.append(current)
        yield current
        current = current.__cause__


class ProviderKeys:
    """The keys of ``provider``; a model and its forks share one of these.

    ``wanted`` is the id or the name of the key that the user chose for the
    conversation, ``wanted_name`` how it was called then. ``clients`` holds what a
    provider keeps for each key.
    """

    def __init__(self, provider: str, env_var: str = "") -> None:
        self.provider = provider
        self.env_var = env_var
        self.wanted = ""
        self.wanted_name = ""
        self.clients: dict[str, Any] = {}
        # What was told of a passed-over key: its id and why, and when.
        self._told: dict[tuple[str, str], float] = {}

    def __repr__(self) -> str:
        return f"ProviderKeys({self.provider!r})"

    @property
    def matters(self) -> bool:
        """Whether there is anything to choose."""
        return bool(self.wanted) or has_several(self.provider)

    def view(self, secret: str) -> dict[str, Any]:
        """The keys for who chooses one (requires blocking): ``provider``, ``rotate``,
        the ``wanted`` id, and ``keys`` with ``id``, ``name``, ``state`` and whether each
        is ``used`` now. The keys themselves are not in it."""
        found = self.listed()
        chosen, now = key_named(found, self.wanted), _with(found, secret)
        rows = []
        for key in found.keys:
            state = state_of(self.provider, key)
            row = {"id": key.id, "name": key.name, "used": key is now}
            rows.append(row | {"state": state.to_dict() if state else None})
        return {
            "provider": self.provider,
            "rotate": found.rotate,
            "wanted": chosen.id if chosen else "",
            "keys": rows,
        }

    def listed(self) -> KeyList:
        return key_list(self.provider, self.env_var)

    def first(self) -> ApiKey | None:
        """The key to ask with now (requires blocking)."""
        found = self.listed()
        return first_usable(found, self.wanted) if found.keys else None

    def refused(
        self, secret: str, exc: BaseException, tried: set[str]
    ) -> ApiKey | None:
        """Remember what ``exc`` says of the key ``secret``; the key that takes over.

        ``tried`` gets the ids that were asked for the same request (blocking).
        """
        fault = key_fault(exc)
        found = self.listed()
        key = _with(found, secret)
        if fault is None or key is None:
            return None
        note_refused(self.provider, key, *fault)
        tried.add(key.id)
        return next_usable(found, self.wanted, tried)

    def may_go_on(self, secret: str, exc: BaseException) -> bool:
        """Whether another key may answer after ``exc``, now or once it has rested."""
        if not self.matters or key_fault(exc) is None:
            return False
        found = self.listed()
        key = _with(found, secret)
        others = [one for one in found.keys if one is not key]
        usable = any(state_of(self.provider, one) is None for one in others)
        return found.rotate and (usable or returns_at(found) is not None)

    def returns_at(self, exc: BaseException) -> float | None:
        """After ``exc``, which is about a key: when the first of several keys that rest
        may be asked again."""
        if not self.matters or key_fault(exc) is None:
            return None
        return returns_at(self.listed())

    def answered(self, secret: str, since: float) -> None:
        """The key ``secret`` did its work for a request that began at ``since``."""
        key = _with(self.listed(), secret)
        if key is None:
            return
        state = state_of(self.provider, key)
        if state is not None and state.at < since:
            note_works(self.provider, key)
        for told in [one for one in self._told if one[0] == key.id]:
            limited = told[1] == LIMITED
            if not limited or time.time() - self._told[told] > _TOLD_AGAIN_S:
                del self._told[told]

    def news(self, secret: str) -> dict[str, Any] | None:
        """What to tell now that ``secret`` is used: the key, and those passed over that
        were not told of before. None when there are none."""
        found = self.listed()
        now = _with(found, secret)
        if now is None:
            return None
        passed: list[dict[str, Any]] = []
        if self.wanted and key_named(found, self.wanted) is None:
            passed.append({"id": self.wanted, "name": self.wanted_name, "why": GONE})
        for key in in_order(found, self.wanted):
            if key is now:
                break
            if (state := state_of(self.provider, key)) is not None:
                row = {"id": key.id, "name": key.name, "why": state.kind}
                passed.append(row | ({"until": state.until} if state.told else {}))
        passed = [one for one in passed if (one["id"], one["why"]) not in self._told]
        if not passed:
            return None
        for one in passed:
            self._told[one["id"], one["why"]] = time.time()
        return {"key": now.name, "key_id": now.id, "passed": passed}


def _with(found: KeyList, secret: str) -> ApiKey | None:
    return next((key for key in found.keys if key.secret == secret and key.id), None)


async def ask_with_keys(
    ask: Callable[[str], Awaitable[T]], secret: str, provider: str, env_var: str = ""
) -> T:
    """What ``ask`` gives for the key ``secret``, or for the next keys of the provider
    where one is refused."""
    keys, tried = ProviderKeys(provider, env_var), set()
    while True:
        since = time.time()
        try:
            answer = await ask(secret)
        except Exception as exc:
            hide_secret(exc, secret)
            other = await asyncio.to_thread(keys.refused, secret, exc, tried)
            if other is None:
                raise
            secret = other.secret
            continue
        await asyncio.to_thread(keys.answered, secret, since)
        return answer


__all__ = ["GONE", "ProviderKeys", "ask_with_keys", "key_fault"]
