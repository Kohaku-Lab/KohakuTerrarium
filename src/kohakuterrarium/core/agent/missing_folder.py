"""Tells that the working folder a creature is given is not there."""

import warnings
from pathlib import Path


class MissingFolderWarning(UserWarning):
    """A creature starts in a working folder that does not exist."""


def missing_folder(given: str | Path) -> str:
    """What is wrong with the working folder ``given``; empty when nothing is."""
    folder = Path(given).resolve()
    if folder.is_dir():
        return ""
    fault = "is a file, not a folder" if folder.exists() else "does not exist"
    return (
        f"The working folder {folder.as_posix()} {fault} (given as {str(given)!r}). "
        "The creature starts, but its tools can do nothing there until the folder exists."
    )


def tell_missing_folder(given: str | Path) -> None:
    """Warn when the working folder ``given`` is not there."""
    if text := missing_folder(given):
        warnings.warn(MissingFolderWarning(text), stacklevel=2)


__all__ = ["MissingFolderWarning", "missing_folder", "tell_missing_folder"]
