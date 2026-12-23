"""The last change of a Drive as the commands show it."""

from collections.abc import Mapping
from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.terrarium.drive.status_change import (
    actor_text,
    change_text,
    change_time,
)


def last_change(say: Say, change: Mapping[str, Any] | None) -> str:
    """What happened to the Drive, who did it and when; ``-`` when nothing did."""
    if not change:
        return "-"
    who = actor_text(change["by"])
    text = change_text(change)
    if text.endswith(f" by {who}"):
        text = say(text.removesuffix(who) + "{who}", who=say(who))
    return f"{say(text)}, {change_time(change)}"


__all__ = ["last_change"]
