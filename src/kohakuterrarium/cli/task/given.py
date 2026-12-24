"""What a command line gives as a task: its words, and the text of a file or of a pipe."""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.cli.words import say
from kohakuterrarium.utils.pipe import holds_unread_text
from kohakuterrarium.utils.stdin_line import decoded, piped_text


class TaskUnusable(Exception):
    """The options give no task that can run; its text is the untranslated reason."""


@dataclass(frozen=True)
class Task:
    """One task and how it runs.

    ``commands`` reads a text that begins with ``/`` as a command or skill.
    ``background_wait`` caps the wait while only background jobs are running;
    ``0`` ends the run with the first turn, ``inf`` sets no limit. ``None`` waits for
    all of them but servers that only wait for requests.
    """

    text: str
    timeout: float | None = None
    background_wait: float | None = None
    foreground: bool = False
    as_json: bool = False
    commands: bool = True


def task_from(args: argparse.Namespace) -> Task | None:
    """The task of the parsed options, or None for a run without one.

    The text of ``--task-file`` follows the words of ``--task``. Alone it is never a
    command. Raises ``OSError`` for a file that cannot be read.
    """
    words, file = args.task, args.task_file
    if words is None and file is None:
        if args.json:
            raise TaskUnusable("--json needs --task or --task-file")
        if getattr(args, "task_foreground", False):
            raise TaskUnusable("--task-foreground needs --task or --task-file")
        return None
    text = _read(file) if file is not None else ""
    if words is not None and file is not None and not text.strip():
        empty = "There is no text in {path}; the task is only what --task says."
        name = say("standard input") if file == "-" else file
        print(say(empty, path=name), file=sys.stderr)
    whole = "\n\n".join(part for part in (words, text) if part and part.strip())
    if not whole:
        raise TaskUnusable("--task needs a non-empty task")
    return Task(
        whole,
        timeout=args.task_timeout,
        background_wait=args.task_background_wait,
        foreground=getattr(args, "task_foreground", False),
        as_json=args.json,
        commands=bool(words and words.strip()),
    )


def _read(file: str) -> str:
    if file == "-":
        return piped_text(sys.stdin.read())
    return decoded(Path(file).read_bytes())


class UnreadInput:
    """Says once that a text on standard input is no part of the task."""

    def __init__(self, args: argparse.Namespace) -> None:
        self._open = args.task is not None and args.task_file is None

    def tell(self) -> None:
        if self._open and holds_unread_text(sys.stdin):
            self._open = False
            unread = "Standard input was not read. Add --task-file - to give it to the creature with the task."
            print(say(unread), file=sys.stderr)


__all__ = ["Task", "TaskUnusable", "UnreadInput", "task_from"]
