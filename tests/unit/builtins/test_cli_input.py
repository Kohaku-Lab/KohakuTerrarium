"""How a plain terminal is read: its end, its errors, a stop and answers to commands."""

import asyncio
import io
import queue
import threading

import pytest

from kohakuterrarium.builtins.inputs import cli
from kohakuterrarium.builtins.inputs.cli import CLIInput, NonBlockingCLIInput
from kohakuterrarium.builtins.user_commands.exit import ExitCommand
from kohakuterrarium.modules.user_command.base import (
    UserCommandContext,
    UserCommandResult,
)


class _Keyboard:
    """A terminal whose lines the test types; ``None`` is its end, an error is raised."""

    def __init__(self):
        self.typed = queue.Queue()
        self.reads = 0

    def isatty(self):
        return True

    def type(self, line):
        self.typed.put(line)

    def readline(self):
        self.reads += 1
        line = self.typed.get(timeout=10)
        if isinstance(line, Exception):
            raise line
        return "" if line is None else line + "\n"


@pytest.fixture
def keyboard(monkeypatch):
    keyboard = _Keyboard()
    monkeypatch.setattr(cli.sys, "stdin", keyboard)
    yield keyboard
    keyboard.type(None)


@pytest.fixture
def errors(monkeypatch):
    errors = []
    monkeypatch.setattr(
        cli.logger, "error", lambda *_, **said: errors.append(said["error"])
    )
    return errors


@pytest.mark.parametrize("kind", [CLIInput, NonBlockingCLIInput])
@pytest.mark.parametrize("stdin", ["none", "ended", "broken"])
async def test_a_terminal_that_ended_or_broke_is_read_once(
    monkeypatch, keyboard, errors, kind, stdin
):
    monkeypatch.setattr(cli.sys, "platform", "win32")
    if stdin == "none":
        monkeypatch.setattr(cli.sys, "stdin", None)
    keyboard.type(OSError("unplugged") if stdin == "broken" else None)
    module = kind()
    await module.start()
    async with asyncio.timeout(30):
        while not module.exit_requested:
            assert await module.get_input() is None
    assert await module.get_input() is None
    assert keyboard.reads == (stdin != "none")
    assert errors == (["unplugged"] if stdin == "broken" else [])


async def test_polling_waits_with_one_reader_until_it_is_stopped(monkeypatch, keyboard):
    monkeypatch.setattr(cli.sys, "platform", "win32")
    module = NonBlockingCLIInput(timeout=0)
    await module.start()
    for _ in range(3):
        assert await module.get_input() is None
    assert keyboard.reads <= 1
    keyboard.type("hello")
    async with asyncio.timeout(30):
        while (event := await module.get_input()) is None:
            pass
    assert (event.content, keyboard.reads) == ("hello", 1)

    await module.stop()
    assert await module.get_input() is None
    assert keyboard.reads == 1


async def test_a_read_that_blocks_leaves_the_loop_free(monkeypatch):
    monkeypatch.setattr(cli.sys, "platform", "linux")
    release = threading.Event()
    module = NonBlockingCLIInput()
    monkeypatch.setattr(module, "_try_read", lambda: None if release.wait(30) else "")
    await module.start()
    reading = asyncio.create_task(module.get_input())
    await asyncio.sleep(0)
    release.set()
    assert await reading is None


async def test_stop_ends_the_wait_and_a_restart_reads_the_line(keyboard):
    module = CLIInput()
    await module.start()
    waiting = asyncio.create_task(module.get_input())
    await asyncio.sleep(0)
    await module.stop()
    assert await asyncio.wait_for(waiting, 30) is None
    assert module.exit_requested is False

    await module.start()
    keyboard.type("typed after the restart")
    event = await asyncio.wait_for(module.get_input(), 30)
    assert event.content == "typed after the restart"


def test_only_piped_lines_are_turns_of_their_own(monkeypatch, keyboard):
    assert CLIInput().serial_turns is False
    for piped in (io.StringIO("one\ntwo\n"), None):
        monkeypatch.setattr(cli.sys, "stdin", piped)
        assert CLIInput().serial_turns is True


async def _asking(kind="confirm"):
    """A started input and the question of a command in it."""
    module = CLIInput()
    await module.start()
    module.command_idle_waiter = lambda: asyncio.sleep(0)
    data = {"type": kind, "options": [{"value": "a", "label": "A"}]}
    asked = asyncio.create_task(
        module.render_command_data(UserCommandResult(data=data), kind)
    )
    await asyncio.sleep(0)
    return module, asked


@pytest.mark.parametrize(
    "kind, answer", [("confirm", "n"), ("select", ""), ("confirm", "/btw question")]
)
async def test_an_answer_to_a_command_comes_by_the_one_reader(keyboard, kind, answer):
    module, asked = await _asking(kind)
    reading = asyncio.create_task(module.get_input())
    keyboard.type(answer)
    assert (await asyncio.wait_for(asked, 30)).output == "cancelled"
    keyboard.type("ordinary")
    assert (await asyncio.wait_for(reading, 30)).content == "ordinary"
    assert keyboard.reads == 2


async def test_the_end_of_the_terminal_answers_with_nothing(keyboard):
    module, asked = await _asking()
    keyboard.type(None)
    assert await module.get_input() is None
    assert (await asyncio.wait_for(asked, 30)).output == "cancelled"
    late = module.render_command_data(
        UserCommandResult(data={"type": "confirm"}), "confirm"
    )
    assert (await asyncio.wait_for(late, 30)).output == "cancelled"


@pytest.mark.parametrize("stop", [True, False])
async def test_a_question_left_by_a_stop_or_a_cancel_makes_room(keyboard, stop):
    module, asked = await _asking()
    if stop:
        await module.stop()
    else:
        asked.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asked

    await module.start()
    data = UserCommandResult(data={"type": "confirm"})
    again = asyncio.create_task(module.render_command_data(data, "confirm"))
    await asyncio.sleep(0)
    reading = asyncio.create_task(module.get_input())
    keyboard.type("n")
    assert (await asyncio.wait_for(again, 30)).output == "cancelled"
    await module.stop()
    assert await asyncio.wait_for(reading, 30) is None


@pytest.mark.parametrize("kind", [CLIInput, NonBlockingCLIInput])
async def test_a_configured_exit_word_ends_the_input(monkeypatch, keyboard, kind):
    """Also where slash commands are installed, as every run does."""
    monkeypatch.setattr(cli.sys, "platform", "win32")
    module = kind(exit_commands=["bye"])
    context = UserCommandContext(input_module=module)
    module.set_user_commands({"exit": ExitCommand()}, context)
    await module.start()
    keyboard.type("hello")
    keyboard.type("BYE")
    heard = []
    async with asyncio.timeout(30):
        while not module.exit_requested:
            heard.append(await module.get_input())
    assert [event.content for event in heard if event] == ["hello"]
    await module.stop()
