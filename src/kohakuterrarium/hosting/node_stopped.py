"""What is told when the node of this computer is stopped for a while."""

from kohakuterrarium.errors import KTError


class NodeStoppedError(KTError, RuntimeError):
    """The node of this computer ended again and again and is stopped for a while.

    ``time`` is the time of day of the next try, empty when there is none.
    """

    def __init__(self, message: str, *, time: str = "") -> None:
        super().__init__(message)
        self.time = time

    def payload(self) -> dict[str, str]:
        said = {"code": "node_stopped", "time": self.time} if self.time else {}
        return {"detail": str(self), **said}
