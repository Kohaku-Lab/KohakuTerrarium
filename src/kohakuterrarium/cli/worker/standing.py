"""How the connection of a paired worker stands, in the words of the terminal."""

import time
from typing import Any

from kohakuterrarium.cli.words import say
from kohakuterrarium.cli.words.layout import wrapped

LINE = 78
AWAY = ("lost", "not_yet")
NEW_ADDRESS = (
    "If it has a new address now, that stands on {host} under Settings > Machines. "
    "Then run here: {command}"
)
NO_MORE = "This computer works for {host} no more."
MOVE = "kt join <address>"
_SINCE = "not reachable since {time}, it tries again"
_STATES = {
    "connected": "connected",
    "lost": _SINCE,
    "not_yet": _SINCE,
    "parted": "disconnected at {host} by its user",
    "removed": "removed at {host} by its user",
}


def stands(row: dict[str, Any]) -> str:
    """One row of ``Place.row`` in a few words."""
    if not row["runs"]:
        return say("not running")
    since = time.strftime("%Y-%m-%d %H:%M", time.localtime(row["at"]))
    return say(_STATES.get(row["state"], "starting"), host=row["host"], time=since)


def to_do(row: dict[str, Any]) -> list[str]:
    """What the user can do about a host that is not reached, as indented lines."""
    if not row["runs"] or row["state"] not in AWAY:
        return []
    told = say(NEW_ADDRESS, host=row["host"], command=MOVE)
    return [f"  {line}" for line in wrapped(told, LINE - 2, whole=MOVE)]


__all__ = ["LINE", "MOVE", "NEW_ADDRESS", "NO_MORE", "stands", "to_do"]
