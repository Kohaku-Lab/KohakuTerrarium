"""How a call ended that failed by nobody's fault: refused, or stopped with its creature."""

import re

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
_EXITED = re.compile(r"(?:Command|Python|Tool) exited with code (-?\d+)")


def plain_end(error: str) -> str:
    """``error`` as one line for the user, or empty when it is a real error."""
    if refused := refusal.read(error):
        kind, tool = refused
        return say(_REFUSED[kind], tool=tool)
    for label in filter(None, FINAL_STATE_LABELS.values()):
        error = error.removeprefix(label)
    known = _STOPPED.get(error.strip())
    return say(known) if known else ""


def exit_line(error: str) -> str:
    """The code a command ended with, for the user, or empty when ``error`` says more."""
    ended = _EXITED.fullmatch(error.strip())
    return say("Ended with code {code}", code=ended[1]) if ended else ""


def last_line(output: str) -> str:
    """The last line that says something: a command that fails says there why."""
    lines = (line.strip() for line in reversed(output.splitlines()))
    return next(filter(None, lines), "")


__all__ = ["exit_line", "last_line", "plain_end"]
