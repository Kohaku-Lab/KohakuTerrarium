"""A task at work: its turn, what follows from it, its answer and exit code."""

import asyncio
import logging
import math
import os
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from kohakuterrarium.builtins.outputs.none import NoneOutput
from kohakuterrarium.builtins.outputs.stdout import StdoutOutput
from kohakuterrarium.cli.piped_input import QuestionNotes, TurnNotes
from kohakuterrarium.cli.task.answer import Account, print_out
from kohakuterrarium.cli.task.given import Task
from kohakuterrarium.cli.task.rest import (
    WAIT_NOTICE_SECONDS,
    OnlyServers,
    TeamAtRest,
)
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.core.turn import FollowUpCapture, TurnCapture, TurnResult
from kohakuterrarium.session.file_note import FILE_NOTE
from kohakuterrarium.terrarium.engine.cli.terminal_input import (
    reads_terminal,
    replace_input,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.creature.host import Creature
    from kohakuterrarium.terrarium.engine.engine import Terrarium

logger = get_logger(__name__)

said_error = deferred("kohakuterrarium.builtins.command_words.turn_error:said_error")

# Exit codes of a task: the run failed, timed out (see also ``cli.stopped``).
FAILED = 1
TIMED_OUT = 124
_TOO_LATE = "No answer within {seconds} s (--task-timeout)."
# So long after its timeout a run is ended from outside its event loop.
_LATE_SECONDS = 30


@contextmanager
def _ended_by(timeout: float | None) -> Iterator[None]:
    """End the process if the block is far beyond ``timeout``, whatever holds it up."""
    if timeout is None:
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
    error = say(_TOO_LATE, seconds=f"{timeout:g}")
    print(say("Error: {error}", error=error), file=sys.stderr, flush=True)
    logger.error("the run did not stop at its timeout", seconds=timeout)
    logging.shutdown()
    os._exit(TIMED_OUT)


class _TaskNotes(QuestionNotes):
    """Names on stderr what the session says beside the answer as well."""

    def on_activity_with_metadata(
        self, activity_type: str, detail: str, metadata: dict | None
    ) -> None:
        super().on_activity_with_metadata(activity_type, detail, metadata)
        if activity_type == FILE_NOTE:
            print(detail, file=sys.stderr)


class TaskRun:
    """One task given to ``focus``, a creature of ``engine`` that has not started yet.

    Its last reply is the answer; its team, if it has one, finishes its work too.
    """

    def __init__(self, engine: "Terrarium", focus: "Creature", task: Task) -> None:
        self._engine, self._agent, self._task = engine, focus.agent, task
        self._started = time.monotonic()
        if reads_terminal(self._agent.input):
            replace_input(self._agent)
        self._agent.output_router.default_output = NoneOutput()
        self._notes = _TaskNotes(self._agent)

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
        account = Account(self._agent, session)
        self._started = time.monotonic()
        with _ended_by(self._task.timeout):
            result = await self._answered()
            if result.ok and self._task.background_wait != 0:
                result = await self._with_team(result)
        told = [one.detail for one in result.activities if one.kind == "command_result"]
        answer = result.text or "\n".join(told)
        code, error = self._outcome(result)
        if self._task.as_json:
            asked = self._notes.asked
            print_out(account.report(answer, result, code, error, asked))
        elif answer:
            print_out(answer)
        if error:
            print(say("Error: {error}", error=error), file=sys.stderr)
        return code

    async def _answered(self) -> TurnResult:
        """The turn of the task, and those its background jobs bring."""
        task, wait = self._task, self._task.background_wait
        if wait == 0:
            return await self._agent.run(
                task.text,
                timeout=task.timeout,
                source="task",
                raise_on_error=False,
                commands=task.commands,
            )
        servers = OnlyServers(self._agent, can_be_told=True)
        return await self._agent.run_until_settled(
            task.text,
            timeout=task.timeout,
            idle_timeout=None if wait is None or math.isinf(wait) else wait,
            on_wait=self._tell_wait,
            wait_notice_every=WAIT_NOTICE_SECONDS,
            enough=servers if wait is None else None,
            source="task",
            raise_on_error=False,
            commands=task.commands,
        )

    async def _with_team(self, result: TurnResult) -> TurnResult:
        """``result`` once no teammate works any more, with what the creature said since."""
        if len(self._engine.list_creatures()) < 2:
            return result
        answered = TurnCapture()
        answered.ended = True
        later = FollowUpCapture(answered)
        left = None
        if self._task.timeout is not None:
            left = max(self._task.timeout - self._elapsed(), 0.0)
        failure = None
        self._agent.output_router.add_secondary(later)
        try:
            rest = TeamAtRest(self._engine, can_be_told=True)
            await asyncio.wait_for(rest.wait(self._tell_wait), left)
        except asyncio.TimeoutError:
            failure = f"exceeded timeout={self._task.timeout}s"
        finally:
            self._agent.output_router.remove_secondary(later)
        return replace(later.fold_into(result, failure), duration_s=self._elapsed())

    def _elapsed(self) -> float:
        return time.monotonic() - self._started

    def _tell_wait(self, jobs: list[str]) -> None:
        wait, hours = self._task.background_wait, int(self._elapsed() // 3600)
        if hours:
            text = "Still waiting after {hours} h for background work: {jobs}"
        elif wait is None or math.isinf(wait):
            text = "Waiting for background work: {jobs}"
        else:
            text = "Waiting up to {seconds} s for background work (--task-background-wait): {jobs}"
        values = {"hours": hours, "seconds": f"{wait or 0:g}"}
        print(say(text, jobs=", ".join(jobs), **values), file=sys.stderr)

    def _outcome(self, result: TurnResult) -> tuple[int, str]:
        """The exit code, and what went wrong."""
        if result.ok:
            return 0, ""
        if result.status == "timeout":
            limit, seconds = self._task.timeout, self._task.background_wait
            text = "The background work did not end within {seconds} s (--task-background-wait)."
            if limit is not None and self._elapsed() >= limit:
                text = _TOO_LATE
                seconds = limit
            return TIMED_OUT, say(text, seconds=f"{seconds or 0:g}")
        kind, text = said_error(
            "",
            str(result.error or result.status),
            refusal=result.error_details.get("refusal"),
            script=True,
        )
        return FAILED, reason(f"{kind}\n{text}" if kind else text)


__all__ = ["FAILED", "TIMED_OUT", "TaskRun"]
