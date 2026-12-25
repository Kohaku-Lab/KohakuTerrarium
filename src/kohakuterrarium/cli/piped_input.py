"""``kt run`` and ``kt resume`` without a terminal: the lines of standard input are the input."""

import asyncio
import sys
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.inputs.cli import CLIInput
from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.outputs.stdout import StdoutOutput
from kohakuterrarium.cli.recipe_terminal import wakes_itself_later
from kohakuterrarium.cli.task.news import LEFT, tell_trouble, tell_unanswered
from kohakuterrarium.cli.words import say
from kohakuterrarium.terrarium.engine.cli.terminal_input import replace_input
from kohakuterrarium.terrarium.task.news import News
from kohakuterrarium.terrarium.task.rest import TeamAtRest
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.deferred import deferred

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent
    from kohakuterrarium.terrarium.creature.host import Creature
    from kohakuterrarium.terrarium.engine.engine import Terrarium

open_engine_commands = deferred(
    "kohakuterrarium.terrarium.engine.cli.commands:open_engine_commands"
)

_POLL_S = 0.2


def stdin_is_piped() -> bool:
    """Whether standard input is a pipe, a file or missing instead of a terminal."""
    return not is_terminal(sys.stdin)


def read_lines(agent: "Agent") -> None:
    """Give a not yet started agent the lines of standard input, and plain output."""
    if type(agent.input) is not CLIInput:
        replace_input(agent, CLIInput(prompt=""))
    if agent.config.output.type == "tui":
        agent.output_router.default_output = StdoutOutput()


class TurnNotes(News):
    """Names on stderr the failed turns of ``agent``, a service that is waited for and the
    questions that nobody can answer."""

    def __init__(self, agent: "Agent") -> None:
        self.failed = False
        self.worked = False
        shown = agent.output_router.default_output
        # Plain output shows a question but takes no answer.
        if getattr(shown, "supports_interactive", None) is None:
            shown.supports_interactive = False
        super().__init__(agent, self._note, failures=True)

    async def on_processing_start(self) -> None:
        self.worked = True

    def _note(self, news: dict[str, Any]) -> None:
        match news["news"]:
            case "question" if not news["answered"]:
                tell_unanswered(news["question"])
            case "failed":
                self.failed = True
                tell_trouble(news)
            case "outage" | "returns":
                tell_trouble(news)


class PipedRun:
    """Follows a creature that reads standard input until its team has nothing left to do.

    Make it before the creature reads its first line.
    """

    def __init__(self, engine: "Terrarium", focus: "Creature") -> None:
        self._engine = engine
        self._focus = focus
        self._rest = TeamAtRest(engine.list_creatures, self._tell_left, {})
        self._notes = {
            member.creature_id: TurnNotes(member.agent)
            for member in engine.list_creatures()
        }

    async def hand_over(self) -> None:
        """Let the focus creature, started without an input, read the lines."""
        for member in self._engine.list_creatures():
            await member.wait_restoration_ready()
        agent = self._focus.agent
        before = agent.input
        read_lines(agent)
        open_engine_commands(self._engine, self._focus)
        await agent.input.start()
        await before.stop()

    async def wait(self) -> int:
        """Return the exit code once the input ended and the work it caused is done.

        ``/exit`` ends the run after its turn. The end of the lines does not end a
        team that a trigger or an input of another member still wakes.
        """
        focus = self._focus
        while focus.is_running:
            if focus.input_finished:
                if getattr(focus.agent.input, "_exit_requested", False):
                    break
                await self._rest.wait(self._tell_wait)
                if not self._woken_later():
                    break
            await asyncio.sleep(_POLL_S)
        notes = self._notes[focus.creature_id]
        unread = getattr(focus.agent.input, "read_error", "")
        if unread:
            why = say("The input cannot be read: {error}", error=unread)
            print(say("Error: {error}", error=why), file=sys.stderr)
        elif not (notes.worked or getattr(focus.agent.input, "heard", True)):
            empty = "Standard input was empty. The creature is asked what is piped in, or --task."
            print(say(empty), file=sys.stderr)
        return int(notes.failed or bool(unread) or focus.status == "error")

    @staticmethod
    def _tell_wait(jobs: list[str]) -> None:
        waiting = "Waiting for background work: {jobs}"
        print(say(waiting, jobs=", ".join(jobs)), file=sys.stderr)

    @staticmethod
    def _tell_left(jobs: list[str]) -> None:
        print(say(LEFT, jobs=", ".join(jobs)), file=sys.stderr)

    def _woken_later(self) -> bool:
        for member in self._engine.list_creatures():
            if not member.is_running:
                continue
            if wakes_itself_later(member.agent):
                return True
            if member is not self._focus and not (
                isinstance(member.agent.input, NoneInput) or member.input_finished
            ):
                return True
        return False
