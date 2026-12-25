"""What this process is called when another KT tells its user about it."""

import re
import sys
from pathlib import Path

from kohakuterrarium.utils.network.host_api import own_port

APP = "the KohakuTerrarium app"
_WORD = re.compile(r"[a-z][a-z-]*")

_given = ""


def set_process_name(name: str) -> None:
    """Name this process; an empty name leaves it to :func:`process_name`."""
    global _given
    _given = name


def process_name() -> str:
    """The app, the server and its port, or the command; empty for anything else."""
    if _given:
        return _given
    port = own_port()
    if port is not None:
        return f"the KohakuTerrarium server on port {port}"
    program = Path(sys.argv[0]).stem if sys.argv else ""
    if not re.fullmatch(r"kt(-[a-z]+)?", program):
        return ""
    # Only a plain word: what follows may be private.
    word = sys.argv[1] if len(sys.argv) > 1 else ""
    return f"`{program} {word}`" if _WORD.fullmatch(word) else f"`{program}`"


__all__ = ["APP", "process_name", "set_process_name"]
