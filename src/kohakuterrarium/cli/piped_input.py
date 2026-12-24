"""``kt run`` and ``kt resume`` without a terminal: the lines of standard input are the input."""

import asyncio
import sys
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.inputs.cli import CLIInput
from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.outputs.stdout import StdoutOutput
from kohakuterrarium.cli.recipe_terminal import wakes_itself_later
from kohakuterrarium.cli.task_end import OnlyServers
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.widgets.legacy import legacy_fallback
from kohakuterrarium.modules.tool.base import has_interactive_responder
from kohakuterrarium.session.file_note import FILE_NOTE
from kohakuterrarium.terrarium.engine.cli.terminal_input import replace_input
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.deferred import deferred

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent
    from kohakuterrarium.terrarium.creature.host import Creature
    from kohakuterrarium.terrarium.engine.engine import Terrarium

outage_line = deferred("kohakuterrarium.builtins.command_words.outage:outage_line")
said_error = deferred("kohakuterrarium.builtins.command_words.turn_error:said_error")
returns_line = deferred(
    "kohakuterrarium.builtins.command_words.turn_error:returns_line"
)
open_engine_commands = deferred(
    "kohakuterrarium.terrarium.engine.cli.commands:open_engine_commands"
)

_POLL_S = 0.2
# How long a message between two creatures may be on its way.
_DELIVERY_S = 0.1
_WAIT_NOTICE_S = 3600.0


def stdin_is_piped() -> bool:
    """Whether standard input is a pipe, a file or missing instead of a terminal."""
    return not is_terminal(sys.stdin)


def read_lines(agent: "Agent") -> None:
    """Give a not yet started agent the lines of standard input, and plain output."""
    if type(agent.input) is not CLIInput:
        replace_input(agent, CLIInput(prompt=""))
    if agent.config.output.type == "tui":
        plain = StdoutOutput()
        plain.supports_interactive = False
        agent.output_router.default_output = plain


class WaitNotes(BaseOutputModule):
    """Names on stderr when a silent service is asked again, or answers again."""

    async def write(self, content: str) -> None:
        pass

    async def write_stream(self, chunk: str) -> None:
        pass

    def on_activity_with_metadata(
        self, activity_type: str, detail: str, metadata: dict[str, Any] | None
    ) -> None:
        if activity_type == "service_outage" and metadata and metadata["outage"]:
            print(outage_line(metadata["outage"]), file=sys.stderr)
        elif activity_type == "processing_error" and (metadata or {}).get("returns_at"):
            print(returns_line(metadata["returns_at"]), file=sys.stderr)


class TaskNotes(WaitNotes):
    """Names on stderr what the session says beside the answer as well."""

    def on_activity_with_metadata(
        self, activity_type: str, detail: str, metadata: dict[str, Any] | None
    ) -> None:
        super().on_activity_with_metadata(activity_type, detail, metadata)
        if activity_type == FILE_NOTE:
            print(detail, file=sys.stderr)


class _Notes(WaitNotes):
    """Names on stderr the failed turns of an agent and the questions nobody can answer
    as well."""

    def __init__(self, agent: "Agent") -> None:
        super().__init__()
        self.failed = False
        self.worked = False
        self._router = agent.output_router
        shown = self._router.default_output
        # Plain output shows a question but takes no answer.
        if getattr(shown, "supports_interactive", None) is None:
            shown.supports_interactive = False
        self._router.add_secondary(self)

    async def on_processing_start(self) -> None:
        self.worked = True

    def on_activity(self, activity_type: str, detail: str) -> None:
        if activity_type == "processing_error":
            self.failed = True
            print(say("Error: {error}", error=reason(detail)), file=sys.stderr)

    def on_activity_with_metadata(
        self, activity_type: str, detail: str, metadata: dict[str, Any] | None
    ) -> None:
        super().on_activity_with_metadata(activity_type, detail, metadata)
        told = metadata or {}
        error = str(told.get("error", ""))
        kind, text = said_error("", error, refusal=told.get("refusal"), script=True)
        if activity_type == "processing_error" and kind:
            detail = f"{kind}\n{text}"
        self.on_activity(activity_type, detail)

    async def emit(self, event: OutputEvent) -> None:
        if event.interactive and not has_interactive_responder(self._router):
            asked = legacy_fallback(event.type, event.payload)
            nobody = "Nobody is here to answer: {question}"
            print(say(nobody, question=asked), file=sys.stderr)
        await super().emit(event)


class PipedRun:
    """Follows a creature that reads standard input until its team has nothing left to do.

    Make it before the creature reads its first line.
    """

    def __init__(
        self, engine: "Terrarium", focus: "Creature", takes_task: bool = False
    ) -> None:
        self._takes_task = takes_task
        self._engine = engine
        self._focus = focus
        self._servers: dict[str, OnlyServers] = {}
        self._notes = {
            member.creature_id: _Notes(member.agent)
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
                await self._work_done()
                if not self._woken_later():
                    break
            await asyncio.sleep(_POLL_S)
        notes = self._notes[focus.creature_id]
        unread = getattr(focus.agent.input, "read_error", "")
        if unread:
            why = say("The input cannot be read: {error}", error=unread)
            print(say("Error: {error}", error=why), file=sys.stderr)
        elif not (notes.worked or getattr(focus.agent.input, "heard", True)):
            empty = "Standard input was empty. The creature is asked what is piped in."
            if self._takes_task:
                empty = "Standard input was empty. The creature is asked what is piped in, or --task."
            print(say(empty), file=sys.stderr)
        return int(notes.failed or bool(unread) or focus.status == "error")

    async def _work_done(self) -> None:
        """Wait out the turns and background jobs of every creature.

        A server that only waits for requests is not waited for.
        """
        while True:
            for member in self._engine.list_creatures():
                agent = member.agent
                enough = self._servers.setdefault(
                    member.creature_id, OnlyServers(agent)
                )
                await agent.wait_until_settled(
                    on_wait=self._tell_wait,
                    wait_notice_every=_WAIT_NOTICE_S,
                    enough=enough,
                )
            await asyncio.sleep(_DELIVERY_S)
            if all(
                member.agent.settled_but_for(self._servers[member.creature_id].jobs)
                for member in self._engine.list_creatures()
                if member.creature_id in self._servers
            ):
                return

    @staticmethod
    def _tell_wait(jobs: list[str]) -> None:
        waiting = "Waiting for background work: {jobs}"
        print(say(waiting, jobs=", ".join(jobs)), file=sys.stderr)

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
