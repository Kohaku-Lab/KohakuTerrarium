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


__all__ = ["names_in"]
