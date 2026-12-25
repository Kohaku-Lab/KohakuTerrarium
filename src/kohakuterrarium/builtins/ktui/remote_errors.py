"""What a call to the server a session runs in can fail with."""

from typing import Any

from kohakuterrarium.builtins.ktui.absence import Absence
from kohakuterrarium.builtins.ktui.words import say


class RemoteError(RuntimeError):
    """``detail``: what went wrong, in the server's words when it answered. ``status``: its
    answer; None when it was not reached or gave none. ``problem``: what a chat app of a
    Gems refused, told apart (``key``, ``text``, ``values``)."""

    def __init__(
        self,
        detail: str,
        status: int | None = None,
        problem: dict[str, Any] | None = None,
    ):
        super().__init__(detail if status is None else f"{status}: {detail}")
        self.status = status
        self.detail = detail
        self.problem = problem


class Unanswered(RemoteError):
    """A machine did not answer the server in time or at all: it may be done or not."""

    def __init__(self, detail: str, status: int) -> None:
        super().__init__(detail)
        self.status = status


class LineLost(RemoteError):
    """The connection went before a call that takes a whole turn was answered."""

    def __init__(self) -> None:
        super().__init__(
            say("the connection went; what became of it is shown once it is back")
        )


class NotRunning(RemoteError):
    """The server is there and does not run the attached session.

    ``away``: set when the machine that has it is away.
    """

    def __init__(self, away: Absence | None = None) -> None:
        said = say("this session does not run in the server now")
        if away is not None:
            then = away.later or say("the session is there again when it is back")
            on = say("this session runs on {machine}", machine=away.machine)
            said = f"{on} · {away} · {then}"
        super().__init__(said)
        self.away = away
