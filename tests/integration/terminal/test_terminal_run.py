"""``kt run`` and ``kt resume`` of a team on the two terminal surfaces.

A person types and reads; only the model and the terminal itself are stand-ins.
"""

import asyncio
from pathlib import Path

import pytest
import yaml

from kohakuterrarium.cli.resume import resume
from kohakuterrarium.cli.run import run
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.llm_seam import install_llm_seam
from tests.helpers.terminal.screens import full_screen, inline
from tests.helpers.waiting import finish_within

pytestmark = pytest.mark.timeout(120)

# Takes longer to write than a test waits for it.
STORY = ScriptEntry("The story begins.\n\n" * 400, "a story", delay_per_chunk=0.1)


def _creature(name: str, **extra) -> dict:
    return {
        "name": name,
        "system_prompt": f"You are {name}.",
        "tool_format": "bracket",
        "output": {"type": "stdout"},
        **extra,
    }


COUNTING = """
from kohakuterrarium.commands.base import BaseCommand, CommandResult
from kohakuterrarium.modules.plugin import BasePlugin


class Total(BaseCommand):
    command_name = "total"
    description = "The sum so far."

    async def _execute(self, args, context):
        return CommandResult(content="three")


class Counting(BasePlugin):
    def contribute_commands(self):
        return {"total": Total()}
"""


@pytest.fixture
def team(tmp_path: Path) -> Path:
    """A root, and a counter with a plugin that listens on the channel ``tasks``."""
    folder = tmp_path / "team"
    (folder / "helper").mkdir(parents=True)
    helper = _creature("helper", input={"type": "none"})
    (folder / "helper" / "config.yaml").write_text(yaml.safe_dump(helper), "utf-8")
    (folder / "counting.py").write_text(COUNTING, "utf-8")
    counting = {"name": "counting", "type": "custom", "class": "Counting"}
    counter = _creature(
        "counter",
        channels={"listen": ["tasks"]},
        plugins=[{**counting, "module": "counting.py"}],
    )
    recipe = {
        "name": "team",
        "root": _creature("root"),
        "creatures": [counter],
        "channels": {"tasks": {"description": "what is to be counted"}},
    }
    (folder / "terrarium.yaml").write_text(
        yaml.safe_dump({"terrarium": recipe}), encoding="utf-8"
    )
    return folder


class _TeamLLM(ScriptedLLM):
    """One model for a team; every creature has a script of its own."""

    def __init__(self, scripts: dict[str, ScriptedLLM]):
        super().__init__()
        self.scripts = scripts

    async def chat(self, messages, **kwargs):
        system = str(messages[0])
        name = next(name for name in self.scripts if f"You are {name}." in system)
        async for chunk in self.scripts[name].chat(messages, **kwargs):
            yield chunk


@pytest.fixture
def says(monkeypatch: pytest.MonkeyPatch):
    """Sets what each creature says, by what it was told.

    A message in a channel reaches the root as well as the creature it is for.
    """

    def script(**answers: list[tuple[str, str]]) -> None:
        scripts = {
            name: ScriptedLLM(
                [ScriptEntry(text, match=told) for told, text in said]
                + [STORY, ScriptEntry("Nothing more to say.")]
            )
            for name, said in answers.items()
        }
        llm = _TeamLLM(scripts)
        install_llm_seam(monkeypatch, lambda: llm)

    return script


def _start(folder: Path, session: Path, io_mode: str) -> asyncio.Task:
    return asyncio.create_task(
        run._run(
            str(folder),
            session=str(session),
            llm=None,
            io_mode=io_mode,
            extra_creatures=[],
            extra_channels=[],
        )
    )


async def test_a_team_on_the_full_screen_and_again_after_a_resume(
    team, says, tmp_path, monkeypatch
):
    spawn = (
        f"[/group_add_node]\n@@config_path={team / 'helper'}\n@@name=extra\n"
        "[group_add_node/]"
    )
    ask = "[/group_send]\n@@to=extra\n@@message=How many pears?\n[group_send/]"
    says(
        root=[
            ("Hello root", "Welcome at the root."),
            ("Make a helper", spawn),
            ("Ask the helper", ask),
            ("What was that", "A story."),
            ("After the break", "Back at work."),
        ],
        counter=[("three apples", "Counted three.")],
        helper=[("How many pears?", "None that I know of.")],
    )
    session = tmp_path / "team.kohakutr"
    with full_screen(monkeypatch) as screen:
        running = _start(team, session, "tui")
        await screen.shows("root", "counter", "#tasks")
        await screen.type("Hello root")
        await screen.shows("Welcome at the root.")

        # Written into the channel, the one that listens answers in its own tab.
        await screen.open_tab("#tasks")
        await screen.type("three apples")
        await screen.shows("three apples")
        await screen.open_tab("counter")
        await screen.shows("Counted three.")
        assert "Welcome at the root." not in screen.text()

        # A creature that starts while the screen is open gets a tab.
        await screen.open_tab("root")
        await screen.type("Make a helper")
        await screen.shows("Allow it to add the creature extra?")
        await screen.click("Allow once")
        await screen.open_tab("helper")
        await screen.open_tab("root")
        await screen.type("Ask the helper")
        await screen.open_tab("helper")
        await screen.shows("None that I know of.")

        # Commands: one of the creature whose tab it is, one of the engine, and one
        # that opens a window in front, as a key does.
        await screen.type("/system_prompt")
        await screen.shows("## Your place in the group")
        await screen.open_tab("root")
        await screen.type("/drives list")
        await screen.shows("No drives in this graph.")
        await screen.type("/module")
        await screen.shows("sandbox")
        await screen.press("escape")
        await screen.press("f2")
        await screen.shows("sandbox")
        await screen.press("escape")

        # Escape ends a turn, and the next message is answered.
        await screen.type("Tell me a story")
        await screen.shows("The story begins.")
        await screen.press("escape")
        await screen.type("What was that")
        await screen.shows("A story.")
        await screen.type("/exit")
        assert await finish_within(running, "leaving", 20) == 0

    with full_screen(monkeypatch) as screen:
        resumed = asyncio.create_task(resume._run(session, None, None, "tui"))
        await screen.shows("Hello root", "Welcome at the root.")
        await screen.open_tab("counter")
        await screen.shows("Counted three.")
        await screen.open_tab("root")
        await screen.type("After the break")
        await screen.shows("Back at work.")
        await screen.type("/exit")
        assert await finish_within(resumed, "leaving", 20) == 0


async def test_a_team_in_the_lines_of_the_terminal_and_again_after_a_resume(
    team, says, tmp_path, monkeypatch
):
    says(
        root=[
            ("Hello root", "Welcome at the root."),
            ("Are you there", "Still here."),
            ("After the break", "Back at work."),
        ],
        counter=[
            ("three apples", "Counted three."),
            ("five pears", "Counted five."),
            ("seven plums", "Counted seven."),
        ],
    )
    session = tmp_path / "team.kohakutr"
    with inline(monkeypatch) as terminal:
        running = _start(team, session, "cli")
        await terminal.shows("root", "counter")
        await terminal.type("Hello root")
        await terminal.shows("Welcome at the root.")

        # The answer of another creature waits in its own view, with a mark at its name.
        await terminal.type("@counter three apples")
        await terminal.shows("●")
        await terminal.type("Are you there")
        await terminal.shows("Still here.")
        assert "Counted three." not in terminal.text()

        # Tab goes there, also with something typed, which is there on the way back.
        terminal.press("half a thought")
        await terminal.shows("half a thought")
        terminal.turn_page()
        terminal.press("\t")
        await terminal.shows("▸ counter", "@counter three apples", "Counted three.")
        assert "Welcome at the root." not in terminal.text()
        terminal.turn_page()
        terminal.press("\t")
        await terminal.shows("▸ root", "half a thought")

        # The list of creatures: filter, look into one, answer it from there.
        terminal.press("\x01")
        await terminal.shows("filter: -")
        terminal.press("cox")
        await terminal.shows("No creature fits the filter.")
        terminal.press("\x7f")
        terminal.turn_page()
        terminal.press(" ")
        await terminal.shows("What you type below goes to this", "Counted three.")
        await terminal.type("five pears")
        await terminal.shows("Counted five.")
        terminal.turn_page()
        terminal.press("\x1b")
        await terminal.shows("▸ root", "half a thought")
        terminal.press("\x15")

        # A creature with a command of a plugin stops and starts again.
        await terminal.type("/stop counter")
        await terminal.shows("Stopped counter")
        await terminal.type("/start counter")
        await terminal.shows("Started counter")

        # Its channels, without the one that only stands for a creature.
        terminal.turn_page()
        await terminal.type("/channels")
        await terminal.shows("listen:", "▸ root")
        listed = terminal.text().split("Channels for root:")[1].split("▸")[0]
        assert "tasks" in listed and "counter" not in listed
        await terminal.type("@counter seven plums")
        terminal.press("\t")
        await terminal.shows("Counted seven.")
        terminal.press("\t")
        await terminal.type("/exit")
        assert await finish_within(running, "leaving", 20) == 0

    with inline(monkeypatch) as terminal:
        resumed = asyncio.create_task(resume._run(session, None, None, "cli"))
        await terminal.shows("Hello root", "Welcome at the root.")
        await terminal.type("After the break")
        await terminal.shows("Back at work.")
        await terminal.type("/exit")
        assert await finish_within(resumed, "leaving", 20) == 0


@pytest.mark.parametrize(
    ("io_mode", "surface"), [("tui", full_screen), ("cli", inline)]
)
async def test_a_message_typed_before_leaving_is_there_after_the_resume(
    io_mode, surface, tmp_path, monkeypatch
):
    folder = tmp_path / "alone"
    folder.mkdir()
    config = _creature("alone", input={"type": "cli"})
    (folder / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    pears = ScriptEntry("Four pears.", match="And the pears?")
    llm = ScriptedLLM([STORY, pears, ScriptEntry("Nothing more to say.")])
    install_llm_seam(monkeypatch, lambda: llm)
    session = tmp_path / "alone.kohakutr"

    with surface(monkeypatch) as screen:
        running = _start(folder, session, io_mode)
        await screen.shows("alone")
        await screen.type("Tell me a story")
        await screen.shows("The story begins.")
        await screen.type("And the pears?")
        await screen.shows("And the pears?")
        await screen.type("/exit")
        assert await finish_within(running, "leaving", 20) == 0

    # A killed process leaves the call of a job without its end.
    store = SessionStore(session)
    # Leaving does not let it begin a turn that would be cut off at once.
    begun = [
        e["content"] for e in store.get_events("alone") if e["type"] == "user_input"
    ]
    assert begun == ["Tell me a story"]
    left = {"name": "explore", "job_id": "agent_explore_1", "task": "look at the pears"}
    store.append_event("alone", "subagent_call", {**left, "background": True})
    store.close(update_status=False)

    with surface(monkeypatch) as screen:
        resumed = asyncio.create_task(resume._run(session, None, None, io_mode))
        await screen.shows("Tell me a story", "And the pears?")
        if "Four pears." not in screen.text():
            await screen.type("/unsent send")
        await screen.shows("Four pears.")
        await screen.type("What else?")
        await screen.shows("Nothing more to say.")
        await screen.type("/exit")
        assert await finish_within(resumed, "leaving", 20) == 0
    assert str(llm.call_log[-1]).count("sub-agent `explore` (look at the pears)") == 1

    store = SessionStore.open_readonly(session)
    # What is said right behind an answer may still join its turn.
    said = [
        e["content"]
        for e in store.get_events("alone")
        if e["type"] in ("user_input", "user_input_injected")
    ]
    store.close(update_status=False)
    assert said == ["Tell me a story", "And the pears?", "What else?"]
