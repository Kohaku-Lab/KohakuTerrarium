"""What can become of an input of the user on a creature's screen."""

from kohakuterrarium.errors import KTError


class InputLeftOutError(KTError):
    """The screen does not know the input; nothing was done."""


class InputUnsureError(KTError):
    """The connection broke off during the input; nobody knows whether it was done."""
