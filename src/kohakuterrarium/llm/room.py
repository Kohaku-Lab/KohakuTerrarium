"""How much of what KT gives a model fits into the context that the model has.

The limits of KT are made for a context of :data:`ROOMY` tokens or more. A
:class:`Room` derives all of them for a smaller one; nothing else decides by the size
of a context. :func:`room_of` tells the room of a model, and :func:`current_room` that
of the model whose tool runs now.
"""

from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

# From this many tokens on every limit is as it is written down.
ROOMY = 100_000
# What a picture takes when no service has counted it yet.
PICTURE_TOKENS = 800


class RoundRoom:
    """What the results of the calls of one answer may take together, in tokens."""

    def __init__(self, tokens: int) -> None:
        self._least = max(1, tokens // 16)
        self._left = tokens
        self._open = 0

    def begin(self) -> None:
        """Count a call that runs now."""
        self._open += 1

    def end(self, tokens: float) -> None:
        """Count its result; what it leaves goes to the calls that still run."""
        self._open -= 1
        self._left -= int(tokens)

    @property
    def share(self) -> int:
        """The most that one of the running calls may return."""
        return max(self._least, self._left // max(1, self._open))


@dataclass(frozen=True)
class Room:
    """The context of one model, and what of it goes to what.

    ``tokens`` is 0 for a model that does not tell its context: nothing is made smaller.
    """

    tokens: int = 0
    # The other calls of the answer that a result shares its place with.
    round: RoundRoom | None = field(default=None, compare=False)

    @property
    def small(self) -> bool:
        """Whether the limits of KT are too large for it."""
        return 0 < self.tokens < ROOMY

    def of(self, limit: int) -> int:
        """The part of ``limit`` that is in proportion to this context."""
        return max(1, limit * self.tokens // ROOMY) if self.small else limit

    @property
    def opening(self) -> int:
        """Tokens for the system prompt and the list of tools."""
        return self.tokens * 3 // 8

    @property
    def tools(self) -> int:
        """Tokens that the list of tools has at least, whatever the prompt takes."""
        return self.tokens // 6

    @property
    def results(self) -> int:
        """Tokens for the results of the calls of one answer together."""
        return self.tokens * 3 // 8

    @property
    def result(self) -> int:
        """Tokens that the result of one call may take; 0 without a limit."""
        if not self.small:
            return 0
        return min(self.results, self.round.share) if self.round else self.results

    @property
    def attached(self) -> int:
        """Tokens for the rule files that belong to the project and the user."""
        return self.tokens // 8

    @property
    def message(self) -> int:
        """The longest message; of a longer one the model gets :attr:`attached`.

        A large context takes all that may fit: sizes are estimated, within a quarter.
        """
        return self.tokens * 3 // 8 if self.small else self.tokens * 5 // 4

    @property
    def request(self) -> int:
        """The largest request: beside it stays room for the answer."""
        return self.tokens * 7 // 8 if self.small else self.tokens

    def shared(self, left: int) -> "Room":
        """The same room for the calls of a new answer, which share the ``left`` tokens."""
        if not self.small:
            return self
        most = max(self.attached, min(self.results, left))
        return Room(self.tokens, RoundRoom(most))


def room_of(llm: Any) -> Room:
    """The room of ``llm``: what its preset says, or less when its service told less."""
    if getattr(llm, "stands_in", False) is True:
        return Room()
    told = (_count(getattr(llm, name, 0)) for name in _SOURCES)
    return Room(min(filter(None, told), default=0))


_SOURCES = ("_profile_max_context", "told_window")
_current: ContextVar[Room] = ContextVar("model_room", default=Room())


def current_room() -> Room:
    """The room of the model that gets what is made here."""
    return _current.get()


def enter_room(room: Room) -> None:
    """Make ``room`` the current one until the present task ends."""
    _current.set(room)


def _count(value: Any) -> int:
    return value if type(value) is int and value > 0 else 0


__all__ = [
    "PICTURE_TOKENS",
    "ROOMY",
    "Room",
    "RoundRoom",
    "current_room",
    "enter_room",
    "room_of",
]
