"""What a task prints on standard output: the answer, or all about it as JSON."""

import errno
import json
import os
import sys
from pathlib import Path
from typing import Any

from kohakuterrarium.cli.task.given import Task
from kohakuterrarium.cli.task.news import with_way_to_wait
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.utils.deferred import deferred

said_error = deferred("kohakuterrarium.builtins.command_words.turn_error:said_error")

# Exit codes of a task: the run failed, timed out (see also ``cli.stopped``).
FAILED = 1
TIMED_OUT = 124
TOO_LATE = "No answer within {seconds} s (--task-timeout)."
# So exact are the seconds an answer took.
_CLOCK_SECONDS = 0.05


def answered(
    task: Task, facts: dict[str, Any], session: Path | None, questions: list[str]
) -> int:
    """Print the answer of a task that has ended; the exit code.

    ``facts`` are those of an ``Account``, ``session`` is the file ``kt resume`` goes on
    with, None for a run that is not saved.
    """
    code, error = _outcome(task, facts)
    if task.as_json:
        print_out(_report(facts, session, code, error, questions))
    elif facts["answer"]:
        print_out(facts["answer"])
    if error:
        print(say("Error: {error}", error=error), file=sys.stderr)
    return code


def _outcome(task: Task, facts: dict[str, Any]) -> tuple[int, str]:
    """The exit code, and what went wrong."""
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
    error = reason(f"{kind}\n{text}" if kind else text)
    return FAILED, with_way_to_wait(error, facts.get("waiting_off"))


def _report(
    facts: dict[str, Any],
    session: Path | None,
    code: int,
    error: str,
    questions: list[str],
) -> str:
    """All that a program may want to know, as one JSON object."""
    told = {
        "answer": facts["answer"],
        "status": facts["status"],
        "exit_code": code,
        "error": error or None,
        "session": str(session.resolve()) if session else None,
        "model": facts["model"],
        "questions": questions,
        "tools": facts["tools"],
        "tokens": facts["tokens"],
        # A session may be open in an older KT, which does not tell this.
        "all_tokens": facts.get("all_tokens"),
        "seconds": round(facts["seconds"], 1),
    }
    return json.dumps(told, ensure_ascii=False, indent=2)


def print_out(text: str) -> None:
    """Print ``text``; a reader that has seen enough, such as ``head``, is no failure."""
    try:
        print(text, flush=True)
    except OSError as exc:
        # What is still held back would fail again when the process ends.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        gone = (errno.EPIPE, errno.EINVAL) if os.name == "nt" else (errno.EPIPE,)
        if exc.errno not in gone:
            raise


__all__ = ["FAILED", "TIMED_OUT", "TOO_LATE", "answered", "print_out"]
