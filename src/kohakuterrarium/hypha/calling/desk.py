"""Who may call: a code works once and soon ends, a caller comes back with a token."""

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass

CODE_S = 300.0
# How long a caller that was cut off may come back.
AGAIN_S = 24 * 3600.0


@dataclass
class _Code:
    ends: float
    address: str
    name: str
    used: bool = False
    token: str = ""


class CallDesk:
    """The codes and tokens of one server; they live in its memory only."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._codes: dict[str, _Code] = {}
        # By token: the name of the machine, and when it was last seen.
        self._tokens: dict[str, tuple[str, float]] = {}

    def new_code(self, address: str, name: str = "") -> str:
        """A code for one machine that calls at ``address`` and is then called ``name``."""
        now = self._clock()
        self._codes = {key: one for key, one in self._codes.items() if one.ends > now}
        code = secrets.token_urlsafe(18)
        self._codes[code] = _Code(now + CODE_S, address, name)
        return code

    def knows(self, code: str) -> bool:
        """Whether ``code`` can still bring a machine in, or already did."""
        found = self._codes.get(code)
        return found is not None and found.ends > self._clock()

    def state(self, code: str) -> str:
        """``waiting``, ``used`` or ``over``, for who shows the code."""
        found = self._codes.get(code)
        if found is not None and found.used:
            return "used"
        return "waiting" if self.knows(code) else "over"

    def address_of(self, code: str) -> str:
        """Where the machine calls that gets the script for ``code``."""
        found = self._codes.get(code)
        return found.address if found else ""

    def name_of(self, code: str) -> str:
        """The name of the machine that used ``code``; empty before that."""
        found = self._codes.get(code)
        return self._tokens.get(found.token, ("", 0))[0] if found else ""

    def let_in(self, key: str) -> tuple[str, str] | None:
        """The name for a machine that brings a code or a token, and its token from now
        on; None when it brings neither."""
        now = self._clock()
        if self.knows(key) and not self._codes[key].used:
            code = self._codes[key]
            code.used = True
            token = code.token = secrets.token_urlsafe(24)
            self._tokens[token] = (code.name, now)
            return code.name, token
        name, seen = self._tokens.get(key, ("", 0.0))
        if key not in self._tokens or now - seen > AGAIN_S:
            return None
        return name, key

    def called(self, token: str, name: str) -> None:
        """The machine with ``token`` is called ``name`` and is here now."""
        if token in self._tokens:
            self._tokens[token] = (name, self._clock())

    def forget(self, name: str) -> None:
        """A machine may not come back."""
        gone = [token for token, (called, _) in self._tokens.items() if called == name]
        for token in gone:
            del self._tokens[token]


__all__ = ["CODE_S", "CallDesk"]
