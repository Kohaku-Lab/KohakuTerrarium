"""How a terminal says that a service has a request and has not begun to answer."""

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.utils.wording.language import system_language

_SAID = {
    "silent": "The service of {service} has the request and has not begun to answer",
    "works": "The service of {service} is at work and has not begun to answer",
    "thinks": "The model of {service} is thinking and has not begun to answer",
    "again": "The service of {service} did not answer and is asked again, try {n} of {of}",
}


def silence_of(told: list[dict[str, Any]], job: str = "") -> dict[str, Any] | None:
    """The request of the sub-agent's ``job`` among what ``SilenceDesk.told`` gives;
    without one that of the creature itself."""
    return next((one for one in told if one["job"] == job), None)


def silence_line(
    one: dict[str, Any],
    say: Callable[..., str] | None = None,
    time_first: bool = False,
) -> str:
    """The line for one entry of ``SilenceDesk.told``, with how long it is by now.

    ``time_first`` is for a row that may cut its end.
    """
    minutes, seconds = divmod(silent_for(one), 60)
    hours, minutes = divmod(minutes, 60)
    time = (
        f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"
    )
    said = silence_said(one, say)
    return f"{time} · {said}" if time_first else f"{said} · {time}"


def silence_said(one: dict[str, Any], say: Callable[..., str] | None = None) -> str:
    """The line for one entry without its time."""
    say = say or Say(system_language())
    values = {"service": one["service"], "n": one.get("try"), "of": one.get("of")}
    return say(_SAID[one["how"]], **values)


def silent_for(one: dict[str, Any]) -> int:
    """For how many seconds the service of an entry has not begun to answer."""
    since = datetime.fromisoformat(one["waits_since"])
    return max(0, int((datetime.now(timezone.utc) - since).total_seconds()))


__all__ = ["silence_line", "silence_of", "silence_said", "silent_for"]
