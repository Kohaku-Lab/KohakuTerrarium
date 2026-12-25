"""What a task prints on standard output: the answer, or all about it as JSON."""

import errno
import json
import os
import sys
from pathlib import Path
from typing import Any

from kohakuterrarium.cli.task.given import Task
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.utils.deferred import deferred

said_error = deferred("kohakuterrarium.builtins.command_words.turn_error:said_error")

# Exit codes of a task: the run failed, timed out (see also ``cli.stopped``).
FAILED = 1
TIMED_OUT = 124


def give_account(
    account: dict[str, Any], task: Task, session: Path | None, questions: list[str]
) -> int:
    """Print the ``account`` of ``task`` (``TaskWork.run``); the exit code.

    ``session`` is the file ``kt resume`` goes on with, None for a run that is not
    saved, and ``questions`` those that nobody answered.
    """
    code, error = _outcome(account, task)
    if task.as_json:
        told = {
            "answer": account["answer"],
            "status": account["status"],
            "exit_code": code,
            "error": error or None,
            "session": str(session.resolve()) if session else None,
            "model": account["model"],
            "questions": questions,
            "tools": account["tools"],
            "tokens": account["tokens"],
            "seconds": round(account["seconds"], 1),
        }
        print_out(json.dumps(told, ensure_ascii=False, indent=2))
    elif account["answer"]:
        print_out(account["answer"])
    if error:
        print(say("Error: {error}", error=error), file=sys.stderr)
    return code


def _outcome(account: dict[str, Any], task: Task) -> tuple[int, str]:
    """The exit code, and what went wrong."""
    status = account["status"]
    if status == "ok":
        return 0, ""
    if status == "timeout":
        limit, seconds = task.timeout, task.background_wait
        text = "The background work did not end within {seconds} s (--task-background-wait)."
        if limit is not None and account["seconds"] >= limit:
            text = "No answer within {seconds} s (--task-timeout)."
            seconds = limit
        return TIMED_OUT, say(text, seconds=f"{seconds or 0:g}")
    kind, text = said_error(
        "",
        str(account["error"] or status),
        refusal=account["refusal"],
        script=True,
    )
    return FAILED, reason(f"{kind}\n{text}" if kind else text)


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


__all__ = ["FAILED", "TIMED_OUT", "give_account", "print_out"]
