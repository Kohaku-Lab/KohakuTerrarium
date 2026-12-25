"""Terminal input modules for blocking and polled agent interaction."""

import asyncio
import queue
import select
import sys
import threading
from collections.abc import Callable
from typing import Any, TextIO

from kohakuterrarium.builtins.prompt_line import prompt_line
from kohakuterrarium.core.events import TriggerEvent, create_user_input_event
from kohakuterrarium.modules.input.base import BaseInputModule
from kohakuterrarium.modules.user_command.base import UserCommandResult
from kohakuterrarium.session.command_answers import keep_answer, told_by_events
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.stdin_line import next_line, piped_text

logger = get_logger(__name__)
say = deferred("kohakuterrarium.builtins.plain_words:say")

# What ends the input where no user commands are.
_EXIT_WORDS = frozenset({"/exit", "/quit", "exit", "quit"})
# After these commands nobody answers a question any more.
_LEAVING = ("/exit", "/quit", "/stop")


def _words(given: list[str] | str | None) -> frozenset[str]:
    listed = [given] if isinstance(given, str) else given or ()
    return frozenset(str(word).strip().lower() for word in listed)


def _prompt_of(given: str | None, context: Any) -> str:
    """``given``, else the name of the creature that is talked to."""
    if given is not None:
        return given
    agent = getattr(context, "agent", None)
    name = getattr(getattr(agent, "config", None), "name", "")
    return f"{name}> "


class CLIInput(BaseInputModule):
    """Read terminal lines asynchronously and dispatch slash commands."""

    surface = "plain"
    supports_busy_commands = True

    def __init__(
        self,
        prompt: str | None = None,
        *,
        exit_commands: list[str] | None = None,
    ):
        """``prompt`` stands before the line, by default the name of the creature;
        ``exit_commands`` are the lines that end the input, beside ``/exit``."""
        super().__init__()
        self.prompt = prompt
        self._exit_words = _words(exit_commands)
        self._exit_requested = False
        self._input_closed = False
        # Why reading ended before the end of the input.
        self.read_error = ""
        # Whether anything but blank lines came in.
        self.heard = False
        self._command_answer: asyncio.Future[str] | None = None
        # Takes a line as the answer to a question of a creature, if one is asked; it gets
        # None once no more lines come.
        self.asked: Callable[[str | None], bool] | None = None
        # Whether such a question stands there now, with a prompt of its own.
        self.is_asked: Callable[[], bool] = lambda: False
        self._stopped = asyncio.Event()
        self._asking: asyncio.Task[None] | None = None

    def _is_filler(self, line: str | None) -> bool:
        """Whether it is a blank line between piped requests, not an answer."""
        if line is None or line.strip() or not self.serial_turns:
            return False
        return self._command_answer is None or self._command_answer.done()

    def _write_prompt(self, prompt: str) -> None:
        """Show ``prompt`` to a person; the output of a script stays free of it."""
        if not self.serial_turns:
            prompt_line.show(prompt)

    def _ask(self) -> None:
        """Show the prompt, after what the agent still has to do."""
        if self.serial_turns:
            return
        prompt = _prompt_of(self.prompt, self._user_command_context)
        idle = self.command_idle_waiter
        if idle is None:
            self._write_prompt(prompt)
            return

        async def once_idle() -> None:
            await idle()
            if not (self.exit_requested or self.is_asked()):
                self._write_prompt(prompt)

        self._asking = asyncio.create_task(once_idle())

    def ask_again(self) -> None:
        """Show the prompt again, where a question of a creature stood instead."""
        self._asked()
        self._ask()

    def _asked(self) -> None:
        """The prompt is not needed any more."""
        if self._asking is not None:
            self._asking.cancel()
            self._asking = None

    def put_away(self) -> None:
        """Ask for no more lines: the run ends."""
        self._asked()
        prompt_line.end()

    async def _next_line(self) -> str | None:
        """The next line, or None at the end of the input and once stopped."""
        try:
            line = await next_line(self._read_line, self._stopped)
        finally:
            self._asked()
        if line is not None:
            prompt_line.was_read()
        return line

    @property
    def serial_turns(self) -> bool:
        """Lines piped in are separate requests; typed ones join the running turn."""
        return not is_terminal(sys.stdin)

    @property
    def exit_requested(self) -> bool:
        """Return whether terminal input requested shutdown."""
        return self._exit_requested or self._input_closed

    async def _on_start(self) -> None:
        """Make the input ready to read."""
        self._stopped.clear()
        logger.debug("CLI input started", prompt=self.prompt)

    async def _on_stop(self) -> None:
        """End the wait for a line and for the answer to a prompt."""
        self._stopped.set()
        if self._command_answer is not None and not self._command_answer.done():
            self._command_answer.cancel()
        prompt_line.end()
        logger.debug("CLI input stopped")

    async def get_input(self) -> TriggerEvent | None:
        """Return the next user event, or ``None`` after exit or EOF."""
        if not self._running or self.exit_requested:
            return None

        try:
            self._ask()
            line = await self._next_line()
            while self._is_filler(line):
                line = await self._next_line()
            if line is None and self._stopped.is_set():
                return None

            answer = self._command_answer
            if line is None:
                self._input_closed = True
                if answer is not None and not answer.done():
                    answer.set_result("")
                return None

            line = line.strip()
            self.heard = self.heard or bool(line)
            if answer is not None and not answer.done():
                answer.set_result(line)
                return await self.get_input()

            exits = self._exit_words
            if not exits and not self._user_commands:
                exits = _EXIT_WORDS
            if line.lower() in exits:
                self._exit_requested = True
                return None

            if self.asked is not None:
                if line.lower() in _LEAVING:
                    # The command waits for the turn, and that for an answer.
                    self.asked(None)
                elif not line.startswith("/") and self.asked(line):
                    return await self.get_input()

            if line.startswith("/"):
                if self.defer_command(line):
                    event = create_user_input_event(line)
                    event.context["deferred_input_command"] = True
                    return event
                result = await self.try_user_command(line)
                if result is not None:
                    agent = getattr(self._user_command_context, "agent", None)
                    keep_answer(agent, line, result)
                    if result.error:
                        print(say("Error: {error}", error=result.error))
                    elif told_by_events(result):
                        pass
                    elif result.output and result.consumed:
                        print(result.output)
                    if self._exit_requested:
                        return None
                    if result.consumed:
                        return await self.get_input()
                    if result.output:
                        line = result.output

            return create_user_input_event(line)

        except (KeyboardInterrupt, EOFError):
            self._input_closed = True
            return None
        except Exception as e:
            self._input_closed = True
            self.read_error = str(e) or type(e).__name__
            logger.error("Error reading input", error=str(e))
            return None
        finally:
            answer = self._command_answer
            if self.exit_requested and answer is not None and not answer.done():
                answer.set_result("")
            if self.exit_requested and self.asked is not None:
                self.asked(None)

    async def present_command_result(
        self, result: UserCommandResult, name: str
    ) -> None:
        text = result.output
        if result.error:
            text = say("Error: {error}", error=result.error)
        if text:
            sys.stdout.write(str(text) + "\n")
            sys.stdout.flush()

    def _read_line(self) -> str | None:
        """Read one blocking line from stdin."""
        try:
            stdin = sys.stdin
            if stdin is None:
                return None
            line = stdin.readline()
            if not line:
                return None
            return piped_text(line)
        except (KeyboardInterrupt, EOFError):
            return None

    async def _read_command_answer(self, prompt: str) -> str:
        """Read a modal answer through the active reader, or legacy raw input."""
        if self.exit_requested:
            return ""
        if self.command_idle_waiter is None:
            line = await next_line(lambda: input(prompt), self._stopped)
            return (line or "").strip()
        if self._command_answer is not None:
            raise RuntimeError("A terminal command prompt is already open")
        answer = asyncio.get_running_loop().create_future()
        self._command_answer = answer
        self._write_prompt(prompt)
        try:
            return await answer
        finally:
            self._command_answer = None

    async def render_command_data(
        self, result: UserCommandResult, command_name: str
    ) -> UserCommandResult | None:
        """Render confirm and select command payloads in a plain terminal."""
        data = result.data
        data_type = data.get("type", "")

        if data_type == "confirm":
            print(data.get("message") or say("Are you sure?"))
            answer = await self._read_command_answer("[y/N]: ")
            if answer.lower() in ("y", "yes"):
                action = data.get("action", "")
                args = data.get("action_args", "")
                if action:
                    return await self._execute_followup(action, args)
            return UserCommandResult(output=say("cancelled"), consumed=True)

        if data_type == "select":
            options = data.get("options", [])
            if not options:
                return None
            print(data.get("title") or say("choose"))
            for i, opt in enumerate(options, 1):
                marker = " *" if opt.get("selected") else ""
                label = opt.get("label", opt.get("value", ""))
                extra = opt.get("provider", "")
                extra_str = f"  ({extra})" if extra else ""
                print(f"  {i:>3}. {label}{extra_str}{marker}")
            asked = "Type a number (1 to {n}) or a name; enter alone cancels."
            print("  " + say(asked, n=len(options)))
            choice = await self._read_command_answer("> ")
            if not choice:
                return UserCommandResult(output=say("cancelled"), consumed=True)
            selected = None
            if choice.isdigit():
                idx = int(choice) - 1
                if 0 <= idx < len(options):
                    selected = options[idx]["value"]
            else:
                selected = choice
            if selected:
                action = data.get("action", "")
                if action:
                    return await self._execute_followup(action, selected)
            return UserCommandResult(output=say("cancelled"), consumed=True)

        return None


class NonBlockingCLIInput(BaseInputModule):
    """Poll terminal input without holding the agent loop."""

    surface = "plain"

    def __init__(
        self,
        prompt: str | None = None,
        timeout: float = 0.1,
        *,
        exit_commands: list[str] | None = None,
    ):
        """``prompt`` stands before the line, by default the name of the creature;
        ``exit_commands`` are the lines that end the input."""
        super().__init__()
        self.prompt = prompt
        self._exit_words = _words(exit_commands)
        self.timeout = timeout
        self._buffer = ""
        self._prompt_shown = False
        self._exit_requested = False
        self._read_results: queue.Queue[tuple[bool, str | BaseException | None]] = (
            queue.Queue(maxsize=1)
        )
        self._reader_thread: threading.Thread | None = None

    async def _on_stop(self) -> None:
        """Leave any Windows blocking read to finish in its daemon thread."""
        prompt_line.end()

    @property
    def exit_requested(self) -> bool:
        """Return whether terminal input is permanently closed."""
        return self._exit_requested

    async def get_input(self) -> TriggerEvent | None:
        """Return a complete input line when one is available."""
        if not self._running or self._exit_requested:
            return None

        if sys.stdin is None:
            self._exit_requested = True
            return None

        try:
            if not self._prompt_shown:
                prompt_line.show(_prompt_of(self.prompt, self._user_command_context))
                self._prompt_shown = True

            if sys.platform == "win32":
                line = await self._poll_windows_read()
            else:
                line = await asyncio.to_thread(self._try_read)
            if line is not None:
                self._prompt_shown = False
                prompt_line.was_read()
                if line.strip().lower() in self._exit_words:
                    self._exit_requested = True
                    return None
                return create_user_input_event(line.strip())
        except (KeyboardInterrupt, EOFError):
            self._exit_requested = True
        except Exception as e:
            self._exit_requested = True
            logger.error("Error in non-blocking read", error=str(e))

        return None

    async def _poll_windows_read(self) -> str | None:
        """Poll one daemon-backed Windows stdin read without queueing duplicates."""
        if self._reader_thread is None:
            stdin = sys.stdin
            if stdin is None:
                raise EOFError
            self._reader_thread = threading.Thread(
                target=self._read_windows_line,
                args=(stdin,),
                daemon=True,
                name="non-blocking-cli-input",
            )
            self._reader_thread.start()

        try:
            succeeded, result = self._read_results.get_nowait()
        except queue.Empty:
            await asyncio.sleep(self.timeout)
            if not self._running:
                return None
            try:
                succeeded, result = self._read_results.get_nowait()
            except queue.Empty:
                return None

        self._reader_thread = None
        if succeeded:
            return result if isinstance(result, str) else None
        if isinstance(result, BaseException):
            raise result
        raise EOFError

    def _read_windows_line(self, stdin: TextIO) -> None:
        """Perform one blocking Windows read and publish exactly one result."""
        try:
            line = stdin.readline()
            if not line:
                raise EOFError
        except BaseException as error:
            self._read_results.put((False, error))
        else:
            self._read_results.put((True, piped_text(line)))

    def _try_read(self) -> str | None:
        """Read one POSIX line if select reports stdin readiness."""
        stdin = sys.stdin
        if stdin is None:
            raise EOFError

        ready, _, _ = select.select([stdin], [], [], self.timeout)
        if not ready:
            return None

        line = stdin.readline()
        if not line:
            raise EOFError
        return piped_text(line)
