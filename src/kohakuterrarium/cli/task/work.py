"""A task at work in a process of its own: its turn, what follows from it, its end."""

import logging
import os
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from kohakuterrarium.builtins.inputs.terminal import (
    reads_terminal,
    replace_input,
)
from kohakuterrarium.builtins.outputs.none import NoneOutput
from kohakuterrarium.builtins.outputs.stdout import StdoutOutput
from kohakuterrarium.cli.run.piped_input import TurnNotes
from kohakuterrarium.cli.task.answer import TIMED_OUT, TOO_LATE, answered
from kohakuterrarium.cli.task.given import Task
from kohakuterrarium.cli.task.news import TaskNews
from kohakuterrarium.cli.words import say
from kohakuterrarium.terrarium.task.account import Account
from kohakuterrarium.terrarium.task.news import News
from kohakuterrarium.terrarium.task.work import Work
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.creature.host import Creature
    from kohakuterrarium.terrarium.engine.engine import Terrarium

logger = get_logger(__name__)

# So long after its timeout a run is ended from outside its event loop.
_LATE_SECONDS = 30


@contextmanager
def _ended_by(timeout: float | None) -> Iterator[None]:
    """End the process if the block is far beyond ``timeout``, whatever holds it up.

    A timer has a longest time, some weeks; nobody watches over a longer one.
    """
    if timeout is None or timeout + _LATE_SECONDS > threading.TIMEOUT_MAX:
        yield
        return
    last = threading.Timer(timeout + _LATE_SECONDS, _leave, args=(timeout,))
    last.daemon = True
    last.start()
    try:
        yield
    finally:
        last.cancel()


def _leave(timeout: float) -> None:
    error = say(TOO_LATE, seconds=f"{timeout:g}")
    print(say("Error: {error}", error=error), file=sys.stderr, flush=True)
    logger.error("the run did not stop at its timeout", seconds=timeout)
    logging.shutdown()
    os._exit(TIMED_OUT)


class TaskRun:
    """One task given to ``focus``, a creature of ``engine`` that has not started yet.

    Its last reply is the answer; its team, if it has one, finishes its work too.
    """

    def __init__(self, engine: "Terrarium", focus: "Creature", task: Task) -> None:
        self._agent, self._task = focus.agent, task
        self._news = TaskNews(task.background_wait)
        self._work = Work(focus, engine.list_creatures, task, self._news.tell)
        if reads_terminal(self._agent.input):
            replace_input(self._agent)
        self._agent.output_router.default_output = NoneOutput()
        News(self._agent, self._news.tell)

    def take_in(self, member: "Creature") -> None:
        """Keep a teammate that has not started yet off the terminal; what fails is told."""
        agent = member.agent
        if agent is self._agent:
            return
        if reads_terminal(agent.input):
            replace_input(agent)
        shown = agent.output_router.default_output
        if isinstance(shown, StdoutOutput) or agent.config.output.type == "tui":
            agent.output_router.default_output = NoneOutput()
        TurnNotes(agent)

    async def done(self, session: Path | None) -> int:
        """Run the task to its end, print the answer; the exit code.

        ``session`` is the file the run is saved in.
        """
        account = Account(self._agent)
        with _ended_by(self._task.timeout):
            result = await self._work.done()
        return answered(self._task, account.of(result), session, self._news.asked)


__all__ = ["TaskRun"]
