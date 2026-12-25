"""Slow down guessing at the password of an account."""

import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

FREE_TRIES = 5
STEP_S = 5
LONGEST_WAIT_S = 60
FORGET_S = 3600.0
MOST_NAMES = 10_000
_NAME_LENGTH = 64


@dataclass
class _Wrong:
    """The wrong passwords in a row for one name, and when the last one came."""

    count: int
    at: float


class LoginTries:
    """How long the next login with a name has to wait after wrong passwords.

    The first :data:`FREE_TRIES` are free; then the wait grows by :data:`STEP_S`
    with each wrong password up to :data:`LONGEST_WAIT_S`. Names without an
    account are treated alike. Kept in memory only.
    """

    def __init__(self, now: Callable[[], float] = time.monotonic) -> None:
        self._now = now
        self._lock = threading.Lock()
        self._wrong: dict[str, _Wrong] = {}

    def begin(self, username: str) -> int:
        """The seconds to wait, or 0: the password may be looked at.

        A try that may go on counts as wrong until :meth:`succeeded`, so tries
        sent at the same moment are counted too.
        """
        name = _key(username)
        with self._lock:
            left = self._left(name)
            if left:
                return left
            now = self._now()
            known = self._wrong.get(name)
            if known is None or now - known.at > FORGET_S:
                self._make_room(now)
                known = self._wrong[name] = _Wrong(0, now)
            known.count += 1
            known.at = now
            return 0

    def seconds_left(self, username: str) -> int:
        """How many seconds the next try with ``username`` has to wait."""
        with self._lock:
            return self._left(_key(username))

    def succeeded(self, username: str) -> None:
        """The password was right: forget the wrong ones."""
        with self._lock:
            self._wrong.pop(_key(username), None)

    def _left(self, name: str) -> int:
        known = self._wrong.get(name)
        if known is None or known.count < FREE_TRIES:
            return 0
        wait = min((known.count - FREE_TRIES + 1) * STEP_S, LONGEST_WAIT_S)
        return max(0, math.ceil(known.at + wait - self._now()))

    def _make_room(self, now: float) -> None:
        """Keep the number of names bounded; the most guessed ones stay."""
        if len(self._wrong) < MOST_NAMES:
            return
        for name in [n for n, w in self._wrong.items() if now - w.at > FORGET_S]:
            del self._wrong[name]
        if len(self._wrong) >= MOST_NAMES:
            least = min(self._wrong.items(), key=lambda e: (e[1].count, e[1].at))
            del self._wrong[least[0]]


def _key(username: str) -> str:
    return username.strip().lower()[:_NAME_LENGTH]


_MAKING = threading.Lock()


def login_tries(app: Any) -> LoginTries:
    """The :class:`LoginTries` of ``app``."""
    with _MAKING:
        found = getattr(app.state, "login_tries", None)
        if found is None:
            found = app.state.login_tries = LoginTries()
        return found


__all__ = ["LoginTries", "login_tries"]
