"""Whether another KT has a saved session open, for the lists of sessions."""

import os
from pathlib import Path

from kohakuterrarium.session.occupancy.open_words import OPEN_IN, translated
from kohakuterrarium.utils.file.lock import FileLock


def open_in(path: str | Path, own_name: str = "") -> str:
    """Such as "open in `kt run`", in English; "" when no other process has it open.

    ``own_name`` is the ``process_name`` of a server whose sessions run in a process of
    their own. Requires blocking.
    """
    lock = FileLock(f"{path}.lock")
    try:
        if not lock.is_taken() or lock.read_holder_pid() == os.getpid():
            return ""
    except OSError:
        return ""
    name = lock.read_holder_name()
    if own_name and name == own_name:
        return ""
    return OPEN_IN.format(name=name or "another process")


def said_open_in(path: str | Path) -> str:
    """:func:`open_in` in the language of the terminal."""
    text = open_in(path)
    return translated(text) or text


__all__ = ["open_in", "said_open_in"]
