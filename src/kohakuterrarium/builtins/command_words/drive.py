"""The last change of a Drive as the commands show it."""

from collections.abc import Callable, Mapping
from typing import Any

from kohakuterrarium.terrarium.drive.status_change import (
    actor_text,
    change_text,
    change_time,
)


def last_change(say: Callable[..., str], change: Mapping[str, Any] | None) -> str:
    """What happened to the Drive, who did it and when; ``-`` when nothing did."""
    return f"{said_change(say, change)}, {change_time(change)}" if change else "-"


def said_change(
    say: Callable[..., str],
    change: Mapping[str, Any],
    names: Mapping[str, str] | None = None,
) -> str:
    """What happened to the Drive and who did it; ``names`` has the creatures by id."""
    text, who = change_text(change, names), actor_text(change["by"], names)
    if text.endswith(f" by {who}"):
        return say(text.removesuffix(who) + "{who}", who=say(who))
    return say(text)


__all__ = ["last_change", "said_change"]
