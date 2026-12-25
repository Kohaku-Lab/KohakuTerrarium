"""The files ``kt-link`` keeps, which several of its commands may use at once."""

import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any


def home() -> Path:
    """The folder with one file per session this machine's agents joined."""
    explicit = os.environ.get("KT_LINK_HOME")
    return Path(explicit) if explicit else Path.home() / ".kt-link"


def changed_at(file: Path) -> float:
    try:
        return file.stat().st_mtime
    except FileNotFoundError:
        return 0.0


def _settled(work: Callable[[], Any]) -> Any:
    """``work``, again for a second where Windows refuses a file that another command
    reads or writes just then."""
    for _ in range(50):
        try:
            return work()
        except PermissionError:
            time.sleep(0.02)
    return work()


def replace_file(temp: Path, path: Path) -> None:
    _settled(lambda: os.replace(temp, path))


def read_file(path: Path) -> str:
    return _settled(lambda: path.read_text(encoding="utf-8"))
