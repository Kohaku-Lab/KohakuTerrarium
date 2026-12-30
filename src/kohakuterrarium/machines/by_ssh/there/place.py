"""Where KT lies at a server, all of it below one folder of the user."""

import re
from pathlib import Path

USUAL = "~/.local/share/kohakuterrarium"
# In the folder of an install: it is whole.
WHOLE = "whole.json"
# In the folder of a worker: the install it was started from last, or the user's command.
FROM = "started-from"
_NAME = re.compile(r"[A-Za-z0-9][\w.+-]{0,80}")


def base_of(folder: str) -> Path:
    """The folder for everything; ``folder`` is another one that the user named."""
    return Path(folder or USUAL).expanduser()


def installs(folder: str) -> Path:
    """The installs of KT, a folder for each version."""
    return base_of(folder) / "kt"


def install_of(folder: str, name: str) -> Path:
    return installs(folder) / _checked(name)


def home_of(folder: str, worker: str) -> Path:
    """The folder of the worker of one host."""
    return base_of(folder) / "workers" / _checked(worker)


def python_of(install: Path) -> str:
    return str(install / "python" / "bin" / "python3")


def brought_python() -> Path:
    """The Python that ``hypha`` brings to a computer without one."""
    return Path("~/.cache/kohakuterrarium/python").expanduser()


def _checked(name: str) -> str:
    if not _NAME.fullmatch(name):
        raise ValueError(f"{name!r} is no name of a folder")
    return name


__all__ = [
    "FROM",
    "USUAL",
    "WHOLE",
    "base_of",
    "brought_python",
    "home_of",
    "install_of",
    "installs",
    "python_of",
]
