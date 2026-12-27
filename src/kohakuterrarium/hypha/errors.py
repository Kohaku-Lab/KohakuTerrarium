"""What can go wrong between a creature and the place it works at."""

from kohakuterrarium.errors import KTError


class PlaceTextError(KTError, ValueError):
    """A text that names no place."""


class OfThereError(KTError, ValueError):
    """A path of the other computer where one of this computer is needed."""


class LineError(KTError, ConnectionError):
    """There is no line to a place.

    ``code`` says why, for clients that have words of their own: ``login``, ``locked``,
    ``host_unknown``, ``host_changed``, ``host_differs``, ``no_list``, ``no_answer``,
    ``no_name``, ``no_ssh``, ``no_docker``, ``docker_off``, ``no_container``, ``container_off``, ``no_python``,
    ``not_linux``, ``not_calling``, ``not_open``, ``closed`` or ``failed``. ``do`` is a command that
    helps, to be typed by the user.
    """

    def __init__(
        self, message: str, code: str = "failed", *, do: str = "", **facts: str
    ) -> None:
        super().__init__(message)
        self.code = code
        self.do = do
        self.facts = facts

    def payload(self) -> dict[str, object]:
        """The error as plain data."""
        return {"code": self.code, "message": str(self), "do": self.do, **self.facts}


class LineLostError(LineError):
    """The line closed while a call ran."""


class ThereError(KTError, RuntimeError):
    """A call failed over there; ``kind`` is the name of the exception's class."""

    def __init__(self, message: str, kind: str = "") -> None:
        super().__init__(message)
        self.kind = kind


__all__ = ["LineError", "LineLostError", "OfThereError", "PlaceTextError", "ThereError"]
