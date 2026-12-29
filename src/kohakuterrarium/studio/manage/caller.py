"""Who manages, what they may reach, and what a call gives back."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Protocol

from kohakuterrarium.hosting.running_server import RunningServer

if TYPE_CHECKING:
    from kohakuterrarium.studio.manage.views import SessionView


@dataclass(frozen=True)
class Caller:
    """The one behind a call; ``home`` is the session it lives in, if any.

    ``model`` is the one it uses itself, for creatures of its sessions that have none.
    """

    kind: str
    id: str
    name: str
    home: str = ""
    model: str = ""


@dataclass(frozen=True)
class Reach:
    """The sessions and folders of the account a manager works for.

    ``owner`` and ``folder`` hold for sessions it starts: whose they are, and where
    they work when no folder is named. ``refuses`` knows paths it may not name,
    ``protects`` those it may not change, and ``server`` tells what only the server knows of its settings.
    ``own_server`` gives the server itself, None where the account does not run it. It
    holds a token: nothing of it is told but the state of its start at login.
    ``earlier_dirs`` are session folders from before there were accounts.
    """

    session_dir: Path
    owner: str = ""
    user_id: int | None = None
    folder: str = ""
    refuses: Callable[[str], bool] = lambda path: False
    protects: Callable[[str], bool] = lambda path: False
    server: Callable[[], Mapping[str, Any]] = dict
    own_server: Callable[[], RunningServer | None] = lambda: None
    earlier_dirs: tuple[Path, ...] = ()

    @property
    def session_dirs(self) -> tuple[Path, ...]:
        """Every folder with sessions of the account, the one of new sessions first."""
        return self.session_dir, *self.earlier_dirs


@dataclass(frozen=True)
class Outcome:
    """The words a tool returns; ``did`` is what the call changed, for a diary.

    ``room`` tells of words sent to a channel: the ``room`` as ``kt_send`` takes it, and
    the machines ``held_for`` that get them later.
    """

    text: str
    failed: bool = False
    did: dict[str, Any] | None = field(default=None)
    room: dict[str, Any] | None = field(default=None)


@dataclass(frozen=True)
class Post:
    """What is done in a chat place. ``act`` holds arguments by the action's name."""

    text: str = ""
    files: list[str] = field(default_factory=list)
    react: str = ""
    # Words of the message that ``react`` or ``text`` is for; empty: the last one.
    reply_to: str = ""
    act: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def only_chat(self) -> bool:
        """Whether it holds something that only a chat place can have."""
        return bool(self.react or self.reply_to or self.act)


class Book(Protocol):
    """The manager's own side: its list, its user, and what it hears about."""

    def work(self, args: dict[str, Any], session: "SessionView | None") -> Outcome:
        """Keep its list and its next time; ``session`` is the running one it names."""

    def tell(self, text: str, files: list[str]) -> Outcome:
        """Tell the user a result."""

    async def post(self, address: str, post: Post) -> Outcome | None:
        """Write to a chat place, or to the one the user is in for ``user``.

        ``None`` when no place has this address.
        """

    def follow(self, session: "SessionView", *, always: bool) -> bool:
        """Hear from this session: until its next end, or as long as it exists.

        False when what it does next is no news to this manager.
        """

    def unfollow(self, session: "SessionView", *, ends: bool = False) -> None:
        """Hear nothing more from it; ``ends``: the caller itself stops the session."""

    def saw(self, session: "SessionView", creatures: list[str]) -> None:
        """It has just read the last answers of these creatures of a session."""


__all__ = ["Book", "Caller", "Outcome", "Post", "Reach"]
