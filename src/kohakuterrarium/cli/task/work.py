"""A task of ``kt run`` and ``kt resume`` that this process works on by itself."""

from pathlib import Path
from typing import TYPE_CHECKING

from kohakuterrarium.builtins.outputs.none import NoneOutput
from kohakuterrarium.builtins.outputs.stdout import StdoutOutput
from kohakuterrarium.cli.piped_input import TurnNotes
from kohakuterrarium.cli.task.answer import give_account
from kohakuterrarium.cli.task.given import Task
from kohakuterrarium.cli.task.news import TaskNews
from kohakuterrarium.terrarium.engine.cli.terminal_input import (
    reads_terminal,
    replace_input,
)
from kohakuterrarium.terrarium.task.news import News
from kohakuterrarium.terrarium.task.work import TaskWork

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.creature.host import Creature
    from kohakuterrarium.terrarium.engine.engine import Terrarium


class TaskRun:
    """One task given to ``focus``, a creature of ``engine`` that has not started yet.

    Its last reply is the answer; its team, if it has one, finishes its work too.
    """

    def __init__(self, engine: "Terrarium", focus: "Creature", task: Task) -> None:
        self._engine, self._agent, self._task = engine, focus.agent, task
        if reads_terminal(self._agent.input):
            replace_input(self._agent)
        self._agent.output_router.default_output = NoneOutput()
        self._news = TaskNews(task.background_wait)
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
        team = self._engine.list_creatures
        work = TaskWork(self._agent, team, self._task, self._news.tell)
        account = await work.run()
        return give_account(account, self._task, session, self._news.asked)


__all__ = ["TaskRun"]
