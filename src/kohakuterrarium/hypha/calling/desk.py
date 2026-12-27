"""Who may call: a code works once and soon ends, a caller comes back with a token."""

import math
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

CODE_S = 300.0
# How long a caller that was cut off may come back.
AGAIN_S = 24 * 3600.0


@dataclass
class Entry:
    """One machine that was let in, or waits to be: ``service`` gives the KT whose
    creatures may work there, ``owner`` is the account that made its line, ``name`` is
    what it is called once it is known."""

    address: str
    service: Callable[[], Any]
    ends: float
    name: str = ""
    owner: int | None = None
    token: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    used: bool = False
    # Those it holds now: a new one may be here before the dead one is noticed.
    lines: int = 0


class CallDesk:
    """The codes and tokens of one server; they live in its memory only."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._codes: dict[str, Entry] = {}
        self._tokens: dict[str, Entry] = {}

    def new_code(
        self,
        address: str,
        service: Callable[[], Any],
        name: str = "",
        owner: int | None = None,
    ) -> str:
        """A code for one machine that calls at ``address`` and is then called ``name``."""
        now = self._clock()
        self._codes = {key: one for key, one in self._codes.items() if one.ends > now}
        code = secrets.token_urlsafe(18)
        self._codes[code] = Entry(address, service, now + CODE_S, name, owner)
        return code

    def read(self, code: str) -> Entry | None:
        """What ``code`` stands for; None for one that has run out."""
        found = self._codes.get(code)
        return found if found is not None and found.ends > self._clock() else None

    def state(self, code: str) -> str:
        """``waiting``, ``used`` or ``over``, for who shows the code."""
        found = self._codes.get(code)
        if found is not None and found.used:
            return "used"
        return "waiting" if self.read(code) else "over"

    def let_in(self, key: str) -> Entry | None:
        """The entry of a machine that brings a code or its token; None for neither."""
        entry = self.read(key)
        if entry is not None and not entry.used:
            entry.used = True
            self._tokens[entry.token] = entry
            return entry
        entry = self._tokens.get(key)
        return entry if entry is not None and entry.ends > self._clock() else None

    def called(self, token: str, name: str) -> None:
        """The machine with ``token`` is called ``name`` and is here now; another one of
        its account that had this name has none any more."""
        if (entry := self._tokens.get(token)) is None:
            return
        for other in self._tokens.values():
            if (other.name, other.owner) == (name, entry.owner):
                other.name = ""
        entry.name, entry.ends = name, math.inf
        entry.lines += 1

    def gone(self, token: str) -> None:
        """A line of the machine with ``token`` broke; after the last one it may come back
        for a day."""
        if (entry := self._tokens.get(token)) is None:
            return
        entry.lines -= 1
        if entry.lines <= 0:
            entry.ends = self._clock() + AGAIN_S

    def forget(self, name: str, owner: int | None = None) -> None:
        """A machine of ``owner`` may not come back."""
        self._tokens = {
            key: one
            for key, one in self._tokens.items()
            if (one.name, one.owner) != (name, owner)
        }


__all__ = ["CODE_S", "CallDesk", "Entry"]
