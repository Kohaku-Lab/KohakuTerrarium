"""What a call to the server a session runs in can fail with."""


class RemoteError(RuntimeError):
    """``status``: the server's answer; None when it was not reached or gave none."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status
