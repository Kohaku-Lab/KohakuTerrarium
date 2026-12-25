"""How a terminal says that a creature waits for the service of its model."""

from collections.abc import Callable
from datetime import datetime
from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.utils.wording.language import system_language


def outage_line(
    told: dict[str, Any],
    say: Callable[..., str] | None = None,
    time_first: bool = False,
) -> str:
    """The line for what ``OutageDesk.told`` gives, in the time of this machine.

    ``time_first`` is for a row that may cut its end.
    """
    say = say or Say(system_language())
    service, who, of = told["service"], told.get("who"), told.get("of")
    at = datetime.fromisoformat(told["at"]).astimezone().strftime("%H:%M")
    if who:
        silent = say(
            "The service of {service} does not answer {who}.", service=service, who=who
        )
    else:
        silent = say("The service of {service} does not answer.", service=service)
    if of:
        again = say(
            "Trying again at {time} ({nth} of {of}).", time=at, nth=told["try"], of=of
        )
    else:
        again = say("Trying again at {time} (try {nth}).", time=at, nth=told["try"])
    return f"{again} {silent}" if time_first else f"{silent} {again}"


__all__ = ["outage_line"]
