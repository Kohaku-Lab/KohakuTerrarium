"""What a place offers: its state on this computer, and screens opened in it.

A new place is one more :class:`Place`. Lists of steps, waiting, checks, the
live view and take-over are built on :class:`Screen` and are the same everywhere.
"""

from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.shared.quality import VIEW_QUALITY
from kohakuterrarium.errors import PluginBlockError
from kohakuterrarium.utils.policies import FolderLimits, ProgramPolicy

Region = tuple[int, int, int, int]
Report = Callable[[str], None]

READY = "ready"
CAN_SET_UP = "can_set_up"
SETTING_UP = "setting_up"
NOT_HERE = "not_here"


UNREAD = "[text that cannot be read]"


@dataclass(frozen=True)
class PlaceState:
    """Whether a place can be used here; ``reason`` is a stable code, ``detail`` the words.

    A place that is ready with a reason works, and ``set_up`` brings it what is newer.
    ``usable`` is true while that happens beside the desks, which go on.
    ``told_creature`` is what a creature hears that wants to work there now.
    """

    status: str
    reason: str = ""
    detail: str = ""
    size_mb: int | None = None
    usable: bool = False
    told_creature: str = ""


@dataclass(frozen=True)
class Features:
    """What screens of a place can do.

    ``shared`` marks a place that exists once for the whole computer, such as a
    phone: one creature uses it at a time. ``about`` tells the creature what kind of
    computer it is. ``walled`` is false where programs reach the user's own files.
    ``sleeps`` is true where the programs of a desk go on after it was shut down.
    ``installs`` is false where nothing is set up that could be deleted, ``keeps`` where
    nothing of a desk stays when it ends. ``with_user`` marks a desktop the user works
    at too; its screens are a :class:`SharedScreen`. ``resets`` is false where a
    creature cannot start its desk over, as the user keeps it. ``deaf`` is a code for
    why nothing there can be heard, live or with a ``listen`` step; else it is empty.
    """

    steps: frozenset[str]
    windows: bool = True
    words: bool = True
    files: bool = True
    shared: bool = False
    about: str = ""
    walled: bool = True
    installs: bool = True
    keeps: bool = True
    sleeps: bool = False
    with_user: bool = False
    resets: bool = True
    deaf: str = ""


def steps_of(known: dict[str, "Place"], places: tuple[str, ...]) -> frozenset[str]:
    """The kinds of steps that one or more of ``places`` can do."""
    return frozenset().union(*(known[place].features.steps for place in places))


class BrowserWindow(Protocol):
    """A window of KohakuTerrarium's own browser."""

    async def close(self) -> None: ...


class OpenBrowser(Protocol):
    """Opens such a window; ``around`` is entered while one comes. ``fresh`` says that
    it starts without the logins that are kept."""

    fresh: bool

    def __call__(
        self,
        address: str,
        bounds: Region,
        *,
        around: Callable[[], AbstractAsyncContextManager[None]],
        downloads: Path,
    ) -> Awaitable[BrowserWindow]: ...


def usual_key(session: str, creature: str) -> str:
    """The key of the first desk a creature gets in a session."""
    return f"{session}\0{creature}"


@dataclass(frozen=True)
class Desk:
    """The computer of one creature in one session, and what it may reach.

    ``session`` and ``creature`` say whose it is now. ``key`` stays the same when
    these change; without one it is made of both. ``browser`` gives what opens windows
    of KohakuTerrarium's own browser, if the creature has a part in it at that moment.
    ``folder`` and ``network`` are what the user's settings give, ``limits`` what the
    sandbox of the creature leaves of it; ``programs`` holds those that run here.
    """

    session: str
    creature: str
    folder: Path | None = None
    network: bool = True
    options: dict[str, Any] = field(default_factory=dict)
    key: str = ""
    browser: Callable[[], OpenBrowser | None] | None = field(
        default=None, compare=False
    )
    limits: FolderLimits = FolderLimits()
    programs: ProgramPolicy | None = field(default=None, compare=False)

    @property
    def identity(self) -> str:
        return self.key or usual_key(self.session, self.creature)

    @property
    def online(self) -> bool:
        return self.network and self.limits.network

    def held(self, argv: list[str], *own: str) -> list[str]:
        """``argv`` as a program of this computer that the sandbox holds, for one start.

        ``own`` are the folders of the desk itself.
        """
        if self.programs is None:
            return argv
        try:
            return self.programs.confined(argv, self.folder, write_allow=own)
        except PluginBlockError as exc:
            raise PlaceUnavailableError(str(exc)) from exc


@dataclass(frozen=True)
class DeskInfo:
    """A desk that is kept, running or not."""

    place: str
    id: str
    session: str
    creature: str
    running: bool
    size_bytes: int | None = None
    created: str = ""


@dataclass(frozen=True)
class Window:
    id: str
    title: str
    x: int
    y: int
    width: int
    height: int
    active: bool = False
    # one of the user's own, on a desktop the user works at too
    users: bool = False


@dataclass(frozen=True)
class Words:
    """Text read from the screen and the box it stands in.

    ``parts`` are its single words with their own boxes, when the place knows them.
    ``unread`` is a line that is there but cannot be read; its ``text`` is empty.
    """

    text: str
    x: int
    y: int
    width: int
    height: int
    parts: tuple["Words", ...] = ()
    unread: bool = False

    @property
    def shown(self) -> str:
        """The text as the creature is told it."""
        return UNREAD if self.unread else self.text

    @property
    def center(self) -> tuple[int, int]:
        return self.x + self.width // 2, self.y + self.height // 2


@runtime_checkable
class Screen(Protocol):
    """One open connection to a screen. Failures raise ``ScreenError``."""

    @property
    def size(self) -> tuple[int, int]: ...

    @property
    def alive(self) -> bool:
        """Whether the connection still stands."""
        ...

    @property
    def away(self) -> bool:
        """Whether the connection is being made again; steps wait for it."""
        ...

    @property
    def slow(self) -> bool:
        """Whether ``view`` has to get its pictures in a slower way than usual."""
        ...

    @property
    def note(self) -> str:
        """What the creature should know of this very desk: shown with a look, and after
        steps when it is new."""
        ...

    async def picture(
        self, region: Region | None = None, *, pointer: bool = True
    ) -> bytes:
        """A PNG of the screen or a region, without any scaling."""
        ...

    async def view(
        self,
        *,
        fresh: bool = False,
        fit: tuple[int, int] | None = None,
        quality: int = VIEW_QUALITY,
        wait: float = 0.0,
    ) -> bytes | None:
        """A JPEG for a person, no larger than ``fit``.

        It comes as soon as the screen differs from the last one, at once when it is
        ``fresh``; ``None`` when nothing changed for ``wait`` seconds or another
        request of the same connection came between.
        """
        ...

    async def windows(self) -> list[Window]: ...

    async def words(self, region: Region | None = None) -> list[Words]: ...

    async def exists(self, path: str, text: str = "") -> bool:
        """Whether the file is there and, with ``text``, has that in it."""
        ...

    async def perform(self, step: dict[str, Any]) -> dict[str, Any] | None:
        """Do one checked step; ``run`` answers with ``exit``, ``text`` and ``cut``."""
        ...

    async def let_go(self) -> None:
        """Release every key and button that is still held."""
        ...

    async def close(self) -> None:
        """End this connection; the desk goes on."""
        ...


@dataclass(frozen=True)
class AtWork:
    """The window a creature worked in last; ``users`` when it is one of the user's."""

    title: str
    users: bool = False


@runtime_checkable
class SharedScreen(Screen, Protocol):
    """A screen on the desktop of the user, with the creature's own programs.

    ``perform`` raises ``UserWorksHereError`` and does nothing while the user types or
    clicks in the window the step is for.
    """

    at_work: AtWork | None

    async def others(self) -> list[str]:
        """The titles of the windows the user has open that are not on this screen."""
        ...

    async def show(self, title: str) -> bool:
        """Lay a window on top, also one of the user's; false when none has the title."""
        ...


@dataclass(frozen=True)
class Licence:
    """Terms the user has to accept before a place fetches programs of others."""

    id: str
    text: str
    # names this very text; an acceptance holds for it alone
    fingerprint: str


@runtime_checkable
class Licensed(Protocol):
    """A :class:`Place` whose ``set_up`` first needs an acceptance by the user."""

    async def open_licences(self) -> list[Licence]:
        """The terms that are not accepted yet."""
        ...

    async def accept(self, fingerprints: list[str]) -> None: ...


@runtime_checkable
class Controlled(Protocol):
    """A :class:`Place` with controls of its own in the settings."""

    async def controls(self) -> dict[str, Any]:
        """What they show now, by name."""
        ...

    async def control(self, name: str, value: Any) -> None:
        """Use one of them; a wrong name or value raises ``InvalidRequestError``."""
        ...


@runtime_checkable
class Place(Protocol):
    """A kind of computer a creature can work at."""

    id: str
    features: Features

    async def state(self) -> PlaceState: ...

    async def set_up(self, report: Report) -> None:
        """Make the place ready, or bring it up to date, and tell ``report`` each stage.

        Where that fails, a place that worked before still works.
        """
        ...

    async def open(self, desk: Desk) -> Screen:
        """Start the desk where it stopped, or a new one, and connect to it.

        A further call for a running desk gives a second connection.
        """
        ...

    async def stop(self, desk: Desk) -> None:
        """Shut the desk down; its files and programs stay."""
        ...

    def desk_id(self, desk: Desk) -> str: ...

    async def remove(self, desk_id: str) -> None:
        """Delete a desk with everything in it; none of that name is no error."""
        ...

    async def clear(self) -> None:
        """Delete every desk here and what ``set_up`` made."""
        ...

    async def desks(self, sizes: bool = True) -> list[DeskInfo]:
        """The desks that are kept; without ``sizes`` the answer comes sooner."""
        ...
