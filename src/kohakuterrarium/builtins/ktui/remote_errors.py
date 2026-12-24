"""What a call to the server a session runs in can fail with."""

from kohakuterrarium.builtins.ktui.absence import Absence
from kohakuterrarium.builtins.ktui.words import say


class RemoteError(RuntimeError):
    """``detail``: what went wrong, in the server's words when it answered. ``status``: its
    answer; None when it was not reached or gave none."""

    def __init__(self, detail: str, status: int | None = None):
        super().__init__(detail if status is None else f"{status}: {detail}")
        self.status = status
        self.detail = detail


class AddCutOff(RemoteError):
    """The server lost the machine a creature was being added on: it may be there."""

    def __init__(self, machine: str, status: int) -> None:
        super().__init__(
            say(
                "The connection to {machine} broke while this creature was being added. "
                "If it was added, it appears in the session when {machine} is back.",
                machine=machine,
            )
        )
        self.status = status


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
