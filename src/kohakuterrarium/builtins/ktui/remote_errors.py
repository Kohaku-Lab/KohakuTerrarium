"""What a call to the server a session runs in can fail with."""

from kohakuterrarium.builtins.ktui.absence import Absence


class RemoteError(RuntimeError):
    """``detail``: what went wrong, in the server's words when it answered. ``status``: its
    answer; None when it was not reached or gave none."""

    def __init__(self, detail: str, status: int | None = None):
        super().__init__(detail if status is None else f"{status}: {detail}")
        self.status = status
        self.detail = detail


class NotRunning(RemoteError):
    """The server is there and does not run the attached session.

    ``away``: set when the machine that has it is away.
    """

    def __init__(self, away: Absence | None = None) -> None:
        said = "this session does not run in the server now"
        if away is not None:
            then = away.later or "the session is there again when it is back"
            said = f"this session runs on {away.machine}, {away}; {then}"
        super().__init__(said)
        self.away = away
