"""Somebody new learns ktui where they are: Graph, ``ctrl+k`` and Work, by the real keys.

Each lesson opens once by itself, goes on when its step was really done, and ends when it is
over, skipped or left. ``/lesson`` shows one again.
"""

import asyncio

from kohakutui import App

from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.studio.lessons.kept import kept
from kohakuterrarium.terminal.ktui import KtuiConfig, KtuiShell
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.terminal.ktui_terminal import Terminal

ADD, NAME = "a adds a creature", "n names a channel"
CROSS, OPEN = "to where a creature", "on the name of the channel"
TYPE, PICK = "Type part of a name", "↑↓ picks one"
GOAL, OVER, ENTER = "n sets a goal", "↑↓ goes over", "enter opens it"


def _config(name, folder) -> AgentConfig:
    return AgentConfig(
        name=name,
        system_prompt="You help.",
        agent_path=folder,
        input=InputConfig(type="none"),
        output=OutputConfig(type="stdout"),
    )


async def test_somebody_new_learns_each_page_once(tmp_path, monkeypatch):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    app = App(backend="test", size=(160, 44), interrupt="event", mode="fullscreen")
    async with Terrarium(pwd=str(tmp_path)) as engine:
        creature = await engine.add_creature(
            _config("helper", tmp_path),
            llm=ScriptedLLM(["Hello."] * 5),
            session=str(sessions / "helper.kohakutr"),
        )
        settings = KtuiConfig(renderer="fullscreen")
        shell = KtuiShell(engine, creature.creature_id, settings, app=app)
        shell.attach(creature)
        running = asyncio.create_task(shell.run())
        user = Terminal(app)
        try:
            await user.shows("helper")
            await _graph(user, engine, creature, tmp_path)
            await _palette(user)
            await _work(user)
            await _again(user)
        finally:
            shell.exit()
            await running
    seen = kept(sessions)
    assert seen.new and seen.seen == ("ktui.graph", "ktui.palette", "ktui.work")


async def _graph(user, engine, creature, folder) -> None:
    user.keys("alt+2")
    await user.shows(ADD)
    another = _config("reviewer", folder)
    llm = ScriptedLLM(["Yes."])
    await engine.add_creature(another, llm=llm, graph=creature.graph_id)
    await user.shows(NAME)
    user.keys("n")
    await user.shows("type · enter")
    await user.line("plans")
    await user.shows(CROSS)
    # A key that changes nothing where the cursor is does not end the step.
    user.keys("left", "left", "l")
    await asyncio.sleep(0.3)
    assert CROSS in user.screen
    user.keys("right", "l")
    await user.shows(OPEN)
    user.keys("left", "left", "enter")
    await user.hides(OPEN)


async def _palette(user) -> None:
    user.keys("ctrl+k")
    await user.shows(TYPE)
    user.text("work")
    await user.shows(PICK)
    user.keys("enter")
    await user.hides(PICK)


async def _work(user) -> None:
    user.keys("alt+3")
    await user.shows(GOAL)
    user.keys("n")
    await user.shows("New drive for")
    await user.line("Sort the plums")
    await user.shows(OVER)
    user.keys("down")
    await user.shows(ENTER)
    user.keys("enter")
    await user.hides(ENTER)
    await user.shows("edit the objective")
    user.keys("esc")
    await user.hides("edit the objective")


async def _again(user) -> None:
    # Gone on before the menu of the goal is there, it opens over nothing.
    user.keys("enter", "alt+1")
    await user.shows("#plans")
    await asyncio.sleep(0.5)
    await user.line("/lesson work")
    await user.shows(OVER)
    user.keys("alt+l")
    await user.hides(OVER)
    user.keys("alt+1")
