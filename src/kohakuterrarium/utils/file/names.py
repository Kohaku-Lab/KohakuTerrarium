"""Names in a folder, looked through as text.

A folder of sessions has several files per session. ``os.listdir`` and a comparison
of text cost a quarter of ``Path.iterdir`` and half of ``Path.glob`` there.
"""

import os
from pathlib import Path


def names_in(folder: str | Path) -> list[str]:
    """What is in ``folder``; nothing when there is no such folder (blocking)."""
    try:
        return os.listdir(folder)
    except (FileNotFoundError, NotADirectoryError):
        return []


def names_starting(folder: str | Path, start: str) -> list[str]:
    """What is in ``folder`` that starts like ``start``, in capitals or not."""
    wanted = start.casefold()
    return [name for name in names_in(folder) if name.casefold().startswith(wanted)]


__all__ = ["names_in", "names_starting"]
