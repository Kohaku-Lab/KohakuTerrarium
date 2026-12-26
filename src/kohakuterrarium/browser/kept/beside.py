"""The browser without windows that sessions use while the kept one shows windows."""

import asyncio
from collections.abc import Iterable
from typing import Protocol

from kohakuterrarium.browser.kept.run import Run

# What a cookie is known by; a new one with the same replaces it.
_NAMES = ("name", "domain", "path", "partitionKey")
_SAME_END_S = 60.0
# A browser that is about to end has dropped cookies already; by then it is gone.
_ENDING_S = 0.5
# Any time in the past: a browser drops a cookie that ends then.
_LONG_AGO = 1.0
Jar = dict[tuple, dict]


class HasCookies(Protocol):
    """A browser whose cookies can be read and set."""

    async def cookies(self) -> list[dict]: ...

    async def set_cookies(self, cookies: list[dict]) -> None: ...


class SameLogins:
    """Carries each cookie that changes in one of two browsers over to the other.

    What each held when they were last alike is remembered, so the kept browser may end
    and start again meanwhile. Where both changed a cookie, the kept one is right.
    """

    def __init__(self, beside: HasCookies) -> None:
        self._beside = beside
        self._in_beside: Jar = {}
        self._in_kept: Jar = {}
        self._signed_out: set[tuple] = set()

    async def begin(self, kept: HasCookies) -> None:
        """Give the browser beside every cookie of ``kept``."""
        await self._beside.set_cookies(await kept.cookies())
        await self._look(kept)

    async def even_out(self, kept: HasCookies) -> None:
        kept_now = _jar(await kept.cookies())
        if self._in_kept.keys() - kept_now.keys():
            await asyncio.sleep(_ENDING_S)
            kept_now = _jar(await kept.cookies())
        beside_now = _jar(await self._beside.cookies())
        to_beside = _changes(self._in_kept, kept_now)
        to_kept = _changes(self._in_beside, beside_now)
        for known in to_beside:
            to_kept.pop(known, None)
        if not to_beside and not to_kept:
            return
        await self._beside.set_cookies(list(to_beside.values()))
        await kept.set_cookies(list(to_kept.values()))
        await self._look(kept)
        self._note_gone({**to_beside, **to_kept})

    async def catch_up(self, kept: HasCookies) -> None:
        """Bring ``kept``, which started anew, to where the browser beside is.

        It may have forgotten cookies by ending, and may have back what it had no time
        to drop; only what is new to both comes from it.
        """
        kept_now = _jar(await kept.cookies())
        beside_now = _jar(await self._beside.cookies())
        only_kept = {one: kept_now[one] for one in kept_now.keys() - beside_now.keys()}
        ended = self._signed_out | self._in_beside.keys()
        back = {one: cookie for one, cookie in only_kept.items() if one in ended}
        new = [cookie for one, cookie in only_kept.items() if one not in ended]
        to_kept = _new(kept_now, beside_now) | _ended(back)
        await self._beside.set_cookies(new)
        await kept.set_cookies(list(to_kept.values()))
        await self._look(kept)
        self._note_gone(to_kept)

    async def owed(self) -> bool:
        """Whether something changed beside that the kept browser has not heard of."""
        return bool(_changes(self._in_beside, _jar(await self._beside.cookies())))

    def _note_gone(self, changes: Jar) -> None:
        gone = changes.keys() - self._in_kept.keys()
        self._signed_out = (self._signed_out | gone) - self._in_kept.keys()

    async def _look(self, kept: HasCookies) -> None:
        # Read again, as a browser may refuse a cookie or store it a little differently.
        self._in_kept = _jar(await kept.cookies())
        self._in_beside = _jar(await self._beside.cookies())


class Beside:
    """That browser and the logins it shares with the kept one."""

    def __init__(self, run: Run) -> None:
        self.run = run
        self.logins = SameLogins(run.browser)


def _jar(cookies: Iterable[dict]) -> Jar:
    return {tuple(cookie.get(name) for name in _NAMES): cookie for cookie in cookies}


def _changes(before: Jar, now: Jar) -> Jar:
    """The cookies that are new or different, and those that went, as ones that ended."""
    gone = {known: one for known, one in before.items() if known not in now}
    return _new(before, now) | _ended(gone)


def _new(before: Jar, now: Jar) -> Jar:
    return {
        known: cookie
        for known, cookie in now.items()
        if known not in before or not _alike(before[known], cookie)
    }


def _ended(jar: Jar) -> Jar:
    return {known: ended(cookie) for known, cookie in jar.items()}


def ended(cookie: dict) -> dict:
    """What takes ``cookie`` out of a browser when it is set there."""
    return {**cookie, "expires": _LONG_AGO}


def _alike(one: dict, other: dict) -> bool:
    ends = one.get("expires", -1), other.get("expires", -1)
    lasts = [end == -1 for end in ends]
    same_end = lasts[0] == lasts[1] and abs(ends[0] - ends[1]) < _SAME_END_S
    return one["value"] == other["value"] and same_end
