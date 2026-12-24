"""Typed errors of the computer runtime; every one derives from ``KTError``."""

from kohakuterrarium.errors import ConflictError, InvalidRequestError, KTError
from kohakuterrarium.screen.errors import InputLeftOutError, InputUnsureError


class ComputerError(KTError):
    """Base class; ``str()`` is a short reason fit to show the model."""


class PlaceUnavailableError(ComputerError, RuntimeError):
    """The place cannot be used now: something is missing, or it is being set up."""


class PlaceBusyError(ComputerError, ConflictError):
    """Another creature works in the place; there is only one of it."""


class StepListError(ComputerError, InputLeftOutError, InvalidRequestError):
    """The list of steps cannot be done as written; nothing of it was done."""

    def __init__(self, faults: list[str]) -> None:
        super().__init__("; ".join(faults))
        self.faults = faults


class ScreenError(ComputerError, InputLeftOutError, RuntimeError):
    """The screen refused one operation; the text says why."""


class StepUnsureError(ScreenError, InputUnsureError):
    """The connection broke off during a step; nobody knows whether it was done."""


class UserWorksHereError(ScreenError):
    """Nothing was done, as the user types or clicks in that window now."""

    def __init__(self, title: str) -> None:
        super().__init__(f"the user is working in {title!r}")
        self.title = title


class ScreenLostError(ScreenError):
    """The connection to the screen ended."""
