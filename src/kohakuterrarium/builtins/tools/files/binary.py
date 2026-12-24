"""Which files the text tools leave closed."""

from pathlib import Path

from kohakuterrarium.session.files import is_session_database
from kohakuterrarium.utils.file.guard import is_binary_file


def is_not_text(path: Path) -> bool:
    """Whether ``path`` is no text file; a session is known by its name, unopened.

    Closing a file that KT has open as a database takes the locks of the database.
    """
    return is_session_database(path.name) or is_binary_file(path)


__all__ = ["is_not_text"]
