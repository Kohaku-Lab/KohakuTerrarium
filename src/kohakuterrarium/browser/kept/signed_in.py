"""Which websites the user signs in to at the kept browser, by name only.

A website counts when a filled password field is gone from its page, or when it stores
a new cookie of its server after it asked for a password or sent the user elsewhere to
sign in. What was typed and what a cookie holds is never read.
"""

import asyncio
import math
import time
from collections.abc import Callable
from typing import Protocol

from kohakuterrarium.browser.live.logins import LoginSigns

LOOK_EVERY_S = 0.5
# Cookies that come this soon after the first page of a website are for every visitor.
SETTLED_S = 3.0
# A page that loads shows no field for a moment.
GONE_LOOKS = 2
# How long a login may still go through after the user pressed "Done".
ENDING_S = 5.0


class ShowsLogins(Protocol):
    """A browser that tells what its page in front shows of a login."""

    async def login_signs(self) -> LoginSigns | None: ...


class SignIns:
    """What the looks at the page in front add up to."""

    def __init__(self, found: Callable[[str], None]) -> None:
        self._found = found
        self._host = ""
        # where a password stands in its field, and the looks since that is gone
        self._entered, self._gone = "", 0
        self._first_seen: dict[str, float] = {}
        self._cookies: dict[str, set[str]] = {}
        self._may_sign_in: set[str] = set()

    @property
    def going_on(self) -> bool:
        """A password was entered, and what came of it is not known yet."""
        return bool(self._entered)

    def look(self, signs: LoginSigns, now: float) -> None:
        self._look_at_field(signs)
        self._look_at_cookies(signs, now)
        if signs.host != self._host:
            self._may_sign_in.add(self._host)
            self._host = signs.host

    def _look_at_field(self, signs: LoginSigns) -> None:
        if signs.asks:
            self._may_sign_in.add(signs.host)
            self._entered, self._gone = signs.host if signs.filled else "", 0
        elif self._entered:
            self._gone += 1
            if self._gone >= GONE_LOOKS:
                self._found(self._entered)
                self._entered = ""

    def _look_at_cookies(self, signs: LoginSigns, now: float) -> None:
        known = self._cookies.setdefault(signs.host, set())
        fresh = signs.cookies - known
        known |= fresh
        settled = now - self._first_seen.setdefault(signs.host, now) >= SETTLED_S
        if fresh and settled and signs.host in self._may_sign_in:
            self._found(signs.host)


async def follow(
    session: ShowsLogins, found: Callable[[str], None], left: asyncio.Event
) -> None:
    """Call ``found`` with the name of each website signed in to.

    It ends once the user has ``left`` and the last login went through or did not.
    """
    sign_ins = SignIns(found)
    until = math.inf
    while time.monotonic() < until:
        signs = await session.login_signs()
        if signs is not None:
            sign_ins.look(signs, time.monotonic())
        if left.is_set():
            if not sign_ins.going_on:
                return
            until = min(until, time.monotonic() + ENDING_S)
        await asyncio.sleep(LOOK_EVERY_S)


__all__ = ["SignIns", "follow"]
