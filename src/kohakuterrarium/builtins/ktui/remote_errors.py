"""What a call to the server a session runs in can fail with."""

from kohakuterrarium.builtins.ktui.words import say


class RemoteError(RuntimeError):
    """``detail``: what went wrong, in the server's words when it answered. ``status``: its
    answer; None when it was not reached or gave none."""

    def __init__(self, detail: str, status: int | None = None):
        super().__init__(detail if status is None else f"{status}: {detail}")
        self.status = status
        self.detail = detail


class NotRunning(RemoteError):
    """The server is there and does not run the attached session."""

    def __init__(self) -> None:
        super().__init__(say("this session does not run in the server now"))
