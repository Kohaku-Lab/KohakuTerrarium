"""What can go wrong while a program is fetched."""

from kohakuterrarium.errors import KTError


class FetchError(KTError, RuntimeError):
    """The file did not come, or not as it should be; the text is fit to show the user."""
