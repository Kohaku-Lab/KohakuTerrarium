"""What can go wrong while a program is fetched."""

from kohakuterrarium.errors import KTError


class FetchError(KTError, RuntimeError):
    """The file did not come, or not as it should be; the text is fit to show the user."""


class UnreachableError(FetchError):
    """Nobody answers at the address, or there is no such file."""


class DamagedError(FetchError):
    """What came is not the file: its checksum is another one."""
