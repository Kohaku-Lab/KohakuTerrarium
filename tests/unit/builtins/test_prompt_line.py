"""The plain terminal: the prompt and the text of a turn on lines of their own."""

import asyncio
import io
import queue
import sys
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.inputs.cli import CLIInput
from kohakuterrarium.builtins.outputs.stdout import StdoutOutput


class _Keyboard(io.StringIO):
    """A terminal on which the test types."""

    def __init__(self):
        super().__init__()
        self.typed = queue.Queue()

    def isatty(self):
        return True

    def readline(self, *_):
        return self.typed.get()


@pytest.fixture
def keyboard(monkeypatch):
    keys = _Keyboard()
    monkeypatch.setattr(sys, "stdin", keys)
    yield keys
    keys.typed.put("")


async def _settled():
    for _ in range(5):
        await asyncio.sleep(0)


def _talking(name="moss", **options):
    """An input of the creature ``name`` that a turn of it keeps busy until ``idle``."""
    module, idle = CLIInput(**options), asyncio.Event()
    agent = SimpleNamespace(config=SimpleNamespace(name=name))
    module.set_user_commands({}, SimpleNamespace(agent=agent, extra={}))
    module.command_idle_waiter = idle.wait
    return module, idle


async def _answer(out, *chunks):
    for chunk in chunks:
        await out.write_stream(chunk)
    await out.on_processing_end()


async def test_a_talk_reads_line_by_line(keyboard, capsys):
    module, idle = _talking()
    out = StdoutOutput()
    await module.start()
    reading = asyncio.create_task(module.get_input())
    await _settled()
    assert capsys.readouterr().out == "", "the creature is still busy"
    idle.set()
    await _settled()
    assert capsys.readouterr().out == "moss> "

    # something else than the person gives it a turn
    await _answer(out, "It is ", "noon.")
    assert capsys.readouterr().out == "\nIt is noon.\nmoss> "

    keyboard.typed.put("hello\n")
    event = await asyncio.wait_for(reading, 30)
    assert event.content == "hello"
    await _answer(out, "Good day.")
    assert capsys.readouterr().out == "Good day.\n"

    reading = asyncio.create_task(module.get_input())
    await _settled()
    assert capsys.readouterr().out == "moss> "
    keyboard.typed.put("")
    assert await asyncio.wait_for(reading, 30) is None
    await module.stop()
    assert capsys.readouterr().out == "\n", "what follows has a line of its own"
    await _answer(out, "Still here.")
    assert capsys.readouterr().out == "Still here.\n", "nobody is asked any more"


async def test_no_prompt_follows_the_line_that_leaves(keyboard, capsys):
    module, idle = _talking(exit_commands=["bye"])
    await module.start()
    reading = asyncio.create_task(module.get_input())
    await _settled()
    keyboard.typed.put("bye\n")
    assert await asyncio.wait_for(reading, 30) is None
    idle.set()
    await _settled()
    await module.stop()
    assert module.exit_requested and capsys.readouterr().out == ""


@pytest.mark.parametrize("prompt, shown", [(None, "moss> "), ("? ", "? "), ("", "")])
async def test_a_prompt_of_the_config_is_kept(keyboard, capsys, prompt, shown):
    module, idle = _talking(prompt=prompt)
    idle.set()
    await module.start()
    reading = asyncio.create_task(module.get_input())
    await _settled()
    assert capsys.readouterr().out == shown
    keyboard.typed.put("")
    await reading
    await module.stop()
