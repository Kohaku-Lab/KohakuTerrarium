"""What a task says on standard error while it is worked on, and how it ended."""

import math
import sys

from kohakuterrarium.cli.task.given import Task
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.utils.deferred import deferred

said_error = deferred("kohakuterrarium.builtins.command_words.turn_error:said_error")

# Exit codes of a task: the run failed, timed out (see also ``cli.stopped``).
FAILED = 1
TIMED_OUT = 124
TOO_LATE = "No answer within {seconds} s (--task-timeout)."
# So exact are the seconds an answer took.
_CLOCK_SECONDS = 0.05


def tell(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def servers_end(jobs: list[str]) -> None:
    """These servers are not waited for and end with the run."""
    text = (
        "Still running, but only waiting for requests: {jobs}. The run does not "
        "wait for it and ends it."
    )
    tell(say(text, jobs=", ".join(jobs)))


def wait_for_servers() -> None:
    """How a task waits for its servers too."""
    tell(say("To wait for it: --task-background-wait inf"))


def waits(task: Task, jobs: list[str], elapsed: float) -> None:
    """These background jobs are waited for, ``elapsed`` seconds after the start."""
    wait, hours = task.background_wait, int(elapsed // 3600)
    if hours:
        text = "Still waiting after {hours} h for background work: {jobs}"
    elif wait is None or math.isinf(wait):
        text = "Waiting for background work: {jobs}"
    else:
        text = "Waiting up to {seconds} s for background work (--task-background-wait): {jobs}"
    values = {"hours": hours, "seconds": f"{wait or 0:g}"}
    tell(say(text, jobs=", ".join(jobs), **values))


def outcome(task: Task, facts: dict) -> tuple[int, str]:
    """The exit code, and what went wrong, by the ``facts`` of an ``Account``."""
    if facts["status"] == "ok":
        return 0, ""
    if facts["status"] == "timeout":
        limit, seconds = task.timeout, task.background_wait
        text = "The background work did not end within {seconds} s (--task-background-wait)."
        if limit is not None and facts["seconds"] + _CLOCK_SECONDS >= limit:
            text, seconds = TOO_LATE, limit
        return TIMED_OUT, say(text, seconds=f"{seconds or 0:g}")
    kind, text = said_error(
        "",
        str(facts["error"] or facts["status"]),
        refusal=facts["refusal"],
        script=True,
    )
    return FAILED, reason(f"{kind}\n{text}" if kind else text)


__all__ = [
    "FAILED",
    "TIMED_OUT",
    "TOO_LATE",
    "outcome",
    "servers_end",
    "tell",
    "wait_for_servers",
    "waits",
]
