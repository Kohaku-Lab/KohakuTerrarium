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


def plain_end(error: str) -> str:
    """``error`` as one line for the user, or empty when it is a real error."""
    if refused := refusal.read(error):
        kind, tool = refused
        return say(_REFUSED[kind], tool=tool)
    for label in filter(None, FINAL_STATE_LABELS.values()):
        error = error.removeprefix(label)
    known = _STOPPED.get(error.strip())
    return say(known) if known else ""


__all__ = ["plain_end"]
