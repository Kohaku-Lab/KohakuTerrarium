"""``kt run`` without ``--mode``: who takes what a person types, and when it ends."""

import asyncio
import io
import json
import sys
import time

import pytest
import yaml

from kohakuterrarium.bootstrap import agent_init
from kohakuterrarium.builtins.inputs.cli import CLIInput
from kohakuterrarium.builtins.prompt_line import prompt_line
from kohakuterrarium.cli.run import run
from kohakuterrarium.cli.task.given import Task
from kohakuterrarium.cli.task.work import TaskRun
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

pytest.importorskip("kohakutui")

from kohakuterrarium.terminal.launch import ktui  # noqa: E402

pytestmark = pytest.mark.usefixtures("hurried")

TIMER = [{"type": "timer", "options": {"interval": 3600}, "prompt": "tick"}]


class _Keyboard:
    """Typed lines, then the end of input."""

    def __init__(self, *lines):
        self.lines = list(lines)
        self.readers = []

    def read(self, module):
        self.readers.append(module)
        return self.lines.pop(0) if self.lines else None


@pytest.fixture
def keyboard(monkeypatch):
    keys = _Keyboard("say hi")
    # A read that an earlier test gave up on belongs to the stdin of that test.
    monkeypatch.setattr(sys, "stdin", io.StringIO())
    monkeypatch.setattr(CLIInput, "_read_line", lambda self: keys.read(self))
    return keys


@pytest.fixture
def terminal(monkeypatch):
    def attach(attached=True, foreground=True):
        monkeypatch.setattr(sys.stdin, "isatty", lambda: attached, raising=False)
        monkeypatch.setattr(sys.stdout, "isatty", lambda: attached, raising=False)
        monkeypatch.setattr(
            "kohakuterrarium.cli.run.recipe_terminal._in_foreground", lambda: foreground
        )

    return attach


def _creature(name, **extra):
    return {
        "name": name,
        "system_prompt": f"You are {name}.",
        "llm_profile": "codex/gpt-6-astra",
        "output": {"type": "stdout"},
        **extra,
    }


def _recipe(folder, *, root=None, worker=None):
    data = {"name": "team", "creatures": [_creature("worker", **(worker or {}))]}
    if root is not None:
        data["root"] = _creature("root", **root)
    folder.mkdir()
    (folder / "terrarium.yaml").write_text(
        yaml.safe_dump({"terrarium": data}), encoding="utf-8"
    )
    return str(folder)


async def _run(path, *, io_mode=None, seconds=20.0, extra=(), task=None):
    """The exit code; None when it was still running after ``seconds``."""
    coroutine = run._run(
        path,
        session=None,
        llm=None,
        io_mode=io_mode,
        extra_creatures=list(extra),
        extra_channels=[],
        task=task,
    )
    try:
        return await asyncio.wait_for(coroutine, seconds)
    except asyncio.TimeoutError:
        return None


async def test_a_person_talks_to_the_root(tmp_path, keyboard, terminal, capsys):
    terminal()
    assert await _run(_recipe(tmp_path / "r", root={})) == 0
    out = capsys.readouterr()
    assert "OK" in out.out
    assert "root" in out.err and "kt ui" in out.err
    assert len(keyboard.readers) == 2 and len(set(map(id, keyboard.readers))) == 1


@pytest.mark.parametrize("last", ["/exit", None])
async def test_a_creature_run_ends_when_the_person_leaves(
    tmp_path, keyboard, terminal, capsys, last
):
    terminal()
    keyboard.lines.append(last)
    folder = tmp_path / "solo"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        yaml.safe_dump(_creature("solo")), encoding="utf-8"
    )
    assert await _run(str(folder)) == 0
    assert "OK" in capsys.readouterr().out


@pytest.mark.parametrize("team", [False, True])
@pytest.mark.parametrize("attached", [False, True])
async def test_plain_reads_typed_lines_and_prints_the_answers(
    tmp_path, keyboard, terminal, capsys, team, attached
):
    """Whatever input and output the configuration names, with a trigger too."""
    terminal(attached=attached)
    keyboard.lines.append("/exit")
    own = {"input": {"type": "none"}, "output": {"type": "tui"}, "triggers": TIMER}
    folder = tmp_path / "it"
    if team:
        path = _recipe(folder, root=own)
    else:
        folder.mkdir()
        (folder / "config.yaml").write_text(
            yaml.safe_dump(_creature("solo", **own)), encoding="utf-8"
        )
        path = str(folder)
    assert await _run(path, io_mode="plain") == 0
    assert capsys.readouterr().out.count("OK") == 1


@pytest.mark.parametrize("team", [False, True])
async def test_stop_at_its_own_input_stops_the_creature(
    tmp_path, keyboard, terminal, capsys, team
):
    terminal()
    keyboard.lines += ["/stop", "say more"]
    folder = tmp_path / "it"
    if team:
        path = _recipe(folder, root={})
    else:
        folder.mkdir()
        (folder / "config.yaml").write_text(
            yaml.safe_dump(_creature("solo")), encoding="utf-8"
        )
        path = str(folder)
    # A stop that waits for the input it was typed at would take five seconds.
    assert await _run(path, seconds=4.5) == 0
    assert capsys.readouterr().out.count("OK") == 1


async def test_a_creature_goes_on_after_the_end_of_input_without_a_terminal(
    tmp_path, keyboard, terminal, goes_on
):
    terminal(attached=False)
    folder = tmp_path / "solo"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        yaml.safe_dump(_creature("solo", triggers=TIMER)), encoding="utf-8"
    )
    assert await goes_on(_run(str(folder)), lambda: len(keyboard.readers) == 2)
    assert len(keyboard.readers) == 2


@pytest.mark.parametrize(
    ("root", "worker"),
    [
        ({}, {"triggers": TIMER}),
        ({"triggers": TIMER}, {}),
        ({}, {"startup_trigger": {"prompt": "begin"}}),
    ],
)
async def test_a_recipe_something_wakes_runs_as_it_is(
    tmp_path, keyboard, terminal, capsys, root, worker, goes_on
):
    terminal()
    path = _recipe(tmp_path / "r", root=root, worker=worker)
    assert await goes_on(_run(path))
    assert keyboard.readers == []
    assert "kt ui" not in capsys.readouterr().err


@pytest.mark.parametrize(
    ("io_mode", "attached", "foreground"),
    [("none", True, True), ("none", False, True), (None, True, False)],
)
async def test_nothing_reads_in_the_background_or_when_told_not_to(
    tmp_path, keyboard, terminal, capsys, io_mode, attached, foreground, goes_on
):
    terminal(attached, foreground)
    path = _recipe(tmp_path / "r", root={})
    assert await goes_on(_run(path, io_mode=io_mode))
    assert keyboard.readers == []
    assert "kt ui" not in capsys.readouterr().err


async def test_a_creature_configured_without_input_gets_only_the_hint(
    tmp_path, keyboard, terminal, capsys, goes_on
):
    terminal()
    path = _recipe(tmp_path / "r", worker={"input": {"type": "none"}})
    assert await goes_on(_run(path))
    assert keyboard.readers == []
    assert "kt ui" in capsys.readouterr().err


async def test_a_recipe_with_an_input_of_its_own_runs_as_it_is(
    tmp_path, keyboard, terminal, capsys
):
    """A webhook or a chat bot starts the team, so the keyboard is not needed."""
    terminal()
    declared = {"type": "custom", "module": "./hook.py", "class": "Hook"}
    path = _recipe(tmp_path / "r", root={}, worker={"input": declared})
    (tmp_path / "r" / "hook.py").write_text(
        "import asyncio\n\n"
        "from kohakuterrarium.core.events import create_user_input_event\n"
        "from kohakuterrarium.modules.input.base import BaseInputModule\n\n\n"
        "class Hook(BaseInputModule):\n"
        "    sent = False\n\n"
        "    async def get_input(self):\n"
        "        if self.sent:\n"
        "            await asyncio.sleep(3600)\n"
        "        self.sent = True\n"
        "        return create_user_input_event('ping')\n",
        encoding="utf-8",
    )
    running = asyncio.create_task(_run(path))
    out = err = ""
    while "OK" not in out and not running.done():
        await asyncio.sleep(0.02)
        printed = capsys.readouterr()
        out, err = out + printed.out, err + printed.err
    assert not running.done()
    running.cancel()
    await asyncio.gather(running, return_exceptions=True)
    assert "OK" in out and keyboard.readers == []
    assert "--mode" not in err


async def test_a_screen_that_shows_questions_asks_and_a_task_does_not(
    tmp_path, monkeypatch
):
    gates = {}

    async def screen(engine, *_args):
        for member in engine.list_creatures():
            gates[member.name] = member.agent.plugins.is_enabled("permgate")

    class Watched(TaskRun):
        def __init__(self, engine, focus, task):
            super().__init__(engine, focus, task)
            gates["task"] = focus.agent.plugins.is_enabled("permgate")

    monkeypatch.setattr(ktui, "run_engine_with_ktui", screen)
    monkeypatch.setattr(run, "TaskRun", Watched)
    team = _recipe(tmp_path / "team", root={}, worker={"triggers": TIMER})
    solo = tmp_path / "solo"
    solo.mkdir()
    (solo / "config.yaml").write_text(yaml.safe_dump(_creature("solo")))

    assert await _run(team, io_mode="ktui") == 0
    assert await _run(str(solo), io_mode="ktui", extra=[str(solo)]) == 0
    assert await _run(str(solo), task=Task("work")) == 0
    assert gates == {"root": True, "worker": True, "solo": True, "task": False}


@pytest.mark.parametrize(
    ("answer", "written"),
    [
        ("1", True),
        ("perhaps\ny", True),
        ("", False),
        ("/exit", False),
        ("/stop", False),
    ],
)
async def test_a_typed_line_answers_what_permgate_asks_a_teammate(
    tmp_path, keyboard, terminal, capsys, monkeypatch, answer, written
):
    """Enter alone refuses, and who leaves meanwhile is not held up."""
    terminal()
    target = tmp_path / "made.txt"
    write = f"[/write]\n@@path={target.as_posix()}\nhello\n[write/]"
    script = [ScriptEntry(write, match="go"), ScriptEntry("Finished.")]
    monkeypatch.setattr(
        agent_init, "create_llm_provider", lambda *_args: ScriptedLLM(list(script))
    )
    answers = answer.split("\n")

    def types(module):
        """A person who answers once a question stands there, and leaves after the turn."""
        if keyboard.lines:
            return keyboard.lines.pop(0)

        def is_time() -> bool:
            if answers:
                return prompt_line.prompt == "? "
            return "Finished." in sys.stdout.getvalue()

        end = time.monotonic() + 10
        while not is_time() and time.monotonic() < end:
            time.sleep(0.01)
        return answers.pop(0) if answers and prompt_line.prompt == "? " else "/exit"

    monkeypatch.setattr(CLIInput, "_read_line", types)
    keyboard.lines[:] = ["go"]
    asks = {
        "tool_format": "bracket",
        "tools": ["write"],
        "plugins": [{"name": "permgate"}],
    }
    assert await _run(_recipe(tmp_path / "r", root=asks), io_mode="plain") == 0
    said = capsys.readouterr().out
    assert target.exists() is written
    assert "made.txt" in said and "Finished." in said


@pytest.mark.parametrize(
    ("typed", "made"), [("Yes", True), ("yes, but tidy it first", False), ("no", False)]
)
async def test_the_word_a_card_names_is_its_yes_and_other_words_are_not(
    tmp_path, keyboard, terminal, capsys, monkeypatch, typed, made
):
    """The card promises that its calls run unasked after a yes."""
    terminal()
    target = tmp_path / "made.txt"
    call = f"echo hello > {target.as_posix()}"
    card = f"[/ask]\n@@title=Make it?\n@@then={json.dumps([call])}\n[ask/]"
    script = [
        ScriptEntry(card, match="go"),
        ScriptEntry("Handed in."),
        ScriptEntry(f"[/bash]\n@@command={call}\n[bash/]"),
        ScriptEntry("Finished."),
    ]
    monkeypatch.setattr(
        agent_init, "create_llm_provider", lambda *_args: ScriptedLLM(list(script))
    )
    lines = ["go", typed]
    printed = ""

    def types(module):
        """A person who reads what stands there; a permission is refused by Enter alone."""
        nonlocal printed
        end = time.monotonic() + 10
        while time.monotonic() < end:
            printed += capsys.readouterr().out
            if prompt_line.prompt == "? ":
                return ""
            waits = len(lines) == 2 or "Handed in." in printed
            if prompt_line.prompt and waits:
                break
            time.sleep(0.01)
        if lines:
            return lines.pop(0)
        time.sleep(0.5)
        return "" if prompt_line.prompt == "? " else "/exit"

    monkeypatch.setattr(CLIInput, "_read_line", types)
    asks = {
        "tool_format": "bracket",
        "tools": ["ask", "bash"],
        "plugins": [{"name": "permgate"}],
    }
    assert await _run(_recipe(tmp_path / "r", root=asks), io_mode="plain") == 0
    assert target.exists() is made


@pytest.mark.parametrize(
    ("answer", "told"),
    [("2", 'picked "Large"'), ("Neither of them", "Neither of them"), ("/exit", "")],
)
async def test_a_typed_line_answers_what_a_teammate_asks(
    tmp_path, keyboard, terminal, capsys, monkeypatch, answer, told
):
    """The answer goes to who asked, not to the creature the person talks to."""
    terminal()
    ask = {"title": "Which room?", "wait": True, "options": ["Small", "Large"]}
    script = [
        ScriptEntry("", match="tick", calls=[("ask", ask)]),
        ScriptEntry("Thanks."),
    ]
    models = []

    def model(*_args):
        models.append(ScriptedLLM(list(script)))
        return models[-1]

    monkeypatch.setattr(agent_init, "create_llm_provider", model)
    lines = [answer, "/exit"]

    def types(module):
        end = time.monotonic() + 10
        while lines[0] == answer and prompt_line.prompt != "? ":
            if time.monotonic() > end:
                break
            time.sleep(0.01)
        if lines[0] != answer:
            while "Thanks." not in heard() and time.monotonic() < end:
                time.sleep(0.01)
        return lines.pop(0)

    shown = []

    def heard():
        shown.append(capsys.readouterr().out)
        return "".join(shown)

    monkeypatch.setattr(CLIInput, "_read_line", types)
    asks = {"tools": ["ask"], "startup_trigger": {"prompt": "tick"}}
    team = _recipe(tmp_path / "r", root={}, worker=asks)
    assert await _run(team, io_mode="plain") == 0
    assert heard().count("Which room?") == 1 and "worker: Which room?" in heard()
    read = [str(m.last_messages) for m in models if m.last_messages]
    assert len(read) == 1 and told in read[0]
