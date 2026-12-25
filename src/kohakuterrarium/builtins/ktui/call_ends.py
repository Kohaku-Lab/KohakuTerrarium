"""How a call ended that failed by nobody's fault: refused, or stopped with its creature."""

from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.builtins.plugins.permgate import refusal
from kohakuterrarium.core.jobs.job import (
    AGENT_STOPPED,
    CREATURE_STOPPED,
    FINAL_STATE_LABELS,
    USER_STOPPED,
)

_REFUSED = {
    refusal.DENIED: "You said no to {tool}.",
    refusal.CLOSED: "{tool} did not run: its question was closed.",
    refusal.UNANSWERED: "{tool} did not run: nobody answered in time.",
}
_STOPPED = {
    AGENT_STOPPED: "Stopped together with its creature.",
    CREATURE_STOPPED: "Stopped by the creature.",
    USER_STOPPED: "Stopped by you.",
}
# What stands instead when the user of then was another person.
_BY_OTHERS = {
    _REFUSED[refusal.DENIED]: "{name} said no to {tool}.",
    _STOPPED[USER_STOPPED]: "Stopped by {name}.",
}


def plain_end(error: str, user: str = "") -> str:
    """``error`` as one line for the user, or empty when it is a real error.

    ``user`` is the name of the person who was the user then, if that is not the reader.
    """
    if refused := refusal.read(error):
        kind, tool = refused
        return _said(_REFUSED[kind], user, tool=tool)
    for label in filter(None, FINAL_STATE_LABELS.values()):
        error = error.removeprefix(label)
    known = _STOPPED.get(error.strip())
    return _said(known, user) if known else ""


def _said(text: str, user: str, **values: str) -> str:
    if user and text in _BY_OTHERS:
        return say(_BY_OTHERS[text], name=user, **values)
    return say(text, **values)


__all__ = ["plain_end"]
