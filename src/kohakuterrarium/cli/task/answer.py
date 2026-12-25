"""What a task prints on standard output: the answer, or all about it as JSON."""

import errno
import json
import os
import sys
from pathlib import Path
from typing import Any

from kohakuterrarium.cli.task.given import Task
from kohakuterrarium.cli.task.told import outcome, tell
from kohakuterrarium.cli.words import say


def answered(
    task: Task, facts: dict[str, Any], session: Path | None, questions: list[str]
) -> int:
    """Print the answer of a task that has ended; the exit code.

    ``facts`` are those of an ``Account``, ``session`` is the file ``kt resume`` goes on
    with, None for a run that is not saved.
    """
    code, error = outcome(task, facts)
    if task.as_json:
        print_out(_report(facts, session, code, error, questions))
    elif facts["answer"]:
        print_out(facts["answer"])
    if error:
        tell(say("Error: {error}", error=error))
    return code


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


__all__ = ["answered", "print_out"]
