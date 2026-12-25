"""What a screen must offer so that a panel can show it and let the user work on it."""

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from kohakuterrarium.screen.control import Control
from kohakuterrarium.screen.steps import Steps

# For a still picture, and for one of many while something moves.
STILL_QUALITY, MOVING_QUALITY = 85, 55


@dataclass(frozen=True)
class Glance:
    """What a screen shows, in words."""

    title: str = ""
    url: str = ""
    # a password field has the keyboard, or a secret can be read
    private: bool = False

    def told(self) -> dict[str, Any]:
        return {"title": self.title, "url": self.url, "private": self.private}


class View(Protocol):
    """A connection of one panel to a screen that runs."""

    @property
    def size(self) -> tuple[int, int]: ...

    @property
    def away(self) -> bool:
        """Whether the connection is gone for now and being made again."""

    @property
    def slow(self) -> bool:
        """Whether the usual way of getting live pictures fails here, and a slower one
        gives them."""

    async def view(
        self,
        *,
        fresh: bool = False,
        fit: tuple[int, int] | None = None,
        quality: int = STILL_QUALITY,
        wait: float = 0.0,
    ) -> bytes | None:
        """A JPEG no larger than ``fit``, or ``None`` when nothing changed within ``wait``.

        ``fresh`` gives one in any case.
        """

    async def perform(self, step: dict[str, Any]) -> Any: ...

    async def let_go(self) -> None:
        """Release what is held down."""

    async def close(self) -> None: ...


class Hearing(Protocol):
    """The sound of a screen, live, as 16 bit stereo at 48 kHz."""

    async def next(self) -> bytes:
        """What played since the last call, waited for a short while; what was not asked
        for in time is left out. Raises once no more comes."""
        ...

    async def close(self) -> None: ...


@runtime_checkable
class HearingView(Protocol):
    """A :class:`View` of a screen that can be heard."""

    @property
    def alive(self) -> bool:
        """Whether the connection still stands."""

    async def hear(self) -> Hearing: ...


class Source(Protocol):
    """The screen of one creature, whether it runs now or not."""

    where: str
    control: Control
    steps: Steps
    # whether the creature is in the middle of a list of steps
    doing: bool

    @property
    def running(self) -> bool: ...

    @property
    def over(self) -> bool:
        """Whether this screen never runs again, as another took its place."""

    @property
    def size(self) -> tuple[int, int] | None: ...

    def about(self) -> dict[str, Any]:
        """What the panel shows beside the picture."""

    async def glance(self) -> Glance:
        """What is on the screen now, for a card in the conversation; raises when unsure."""

    def checked(self, step: Any, size: tuple[int, int]) -> list[dict[str, Any]]:
        """An input of the user as steps of this screen; raises for one it does not know."""

    async def viewer(self) -> View:
        """A connection for a panel; starts the screen if needed."""
