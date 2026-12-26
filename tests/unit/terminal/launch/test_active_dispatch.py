"""The commands of the full-screen terminal that need the engine: they are those of the
creature whose tab is in view, and act on that one."""

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandResult,
)
from kohakuterrarium.terminal.launch.commands import _dispatch_active_engine_command
from kohakuterrarium.terrarium.drive.goal_plugin.plugin import GoalPlugin
from kohakuterrarium.testing.llm import ScriptedLLM


class _Probe(BaseUserCommand):
    name = "probe"
    description = "Say on whom it acts"
    layer = CommandLayer.AGENT
    needs_engine = True

    async def _execute(self, args, context):
        return UserCommandResult(output=f"probe on {context.extra['creature_id']}")


class _Probing(BasePlugin):
    name = "probing"

    def contribute_user_commands(self):
        return {"probe": _Probe()}


class _Tabs:
    """The terminal with one tab in view; ``said`` is what was written, and where."""

    def __init__(self, active):
        self.active = active
        self.said = []

    def get_active_tab(self):
        return self.active

    def add_system_notice(self, text, command="", error=False, target=""):
        self.said.append((target, text, error))


async def _types(engine, text, tab="root", focus="root"):
    """What typing ``text`` in ``tab`` writes; ``focus`` is whom the terminal began with."""
    tabs = _Tabs(tab)
    agent = engine.get_creature(focus).agent
    taken = await _dispatch_active_engine_command(text, tabs, engine, agent, focus, {})
    assert taken is bool(tabs.said)
    return tabs.said


async def _add(engine, name, plugin):
    return await engine.add_creature(
        AgentConfig(name=name, system_prompt="plain"),
        creature_id=name,
        llm=ScriptedLLM([]),
        plugins=[plugin],
        io="headless",
    )


@pytest.mark.parametrize("tab", ["#chat", "ghost"])
async def test_beside_the_creatures_it_is_for_whom_the_terminal_began_with(tab):
    async with Terrarium() as engine:
        await _add(engine, "root", _Probing())
        assert await _types(engine, "/probe hi", tab) == [
            ("root", "probe on root", False)
        ]


async def test_a_tab_that_came_with_a_merge_is_its_own_target():
    """Whichever graph lives on, the tab of the other creature is not the focus."""
    async with Terrarium() as engine:
        for name in "ab":
            await _add(engine, name, _Probing())

        async def target(focus, tab):
            [(shown_in, said, _)] = await _types(engine, "/probe", tab, focus)
            assert said == f"probe on {shown_in}"
            return shown_in

        assert await target("a", "b") == "a"
        await engine.connect("a", "b", channel="talk")
        assert await target("a", "b") == "b"
        assert await target("b", "a") == "a"


async def test_the_command_of_a_plugin_goes_when_the_plugin_is_turned_off():
    async with Terrarium() as engine:
        plugins = (await _add(engine, "root", GoalPlugin())).agent.plugins
        [(tab, said, error)] = await _types(engine, "/goal list")
        assert (tab, error) == ("root", False) and "unavailable" not in said.lower()
        # Who types here may do all that the engine can.
        [(_, _, error)] = await _types(engine, "/goal set water the ferns")
        assert not error
        plugins.disable("goal")
        assert await _types(engine, "/goal list") == []


async def test_a_command_answers_in_the_language_of_the_computer(monkeypatch):
    monkeypatch.setenv("LC_ALL", "ja_JP.UTF-8")
    async with Terrarium() as engine:
        await _add(engine, "root", _Probing())
        [(_, said, _)] = await _types(engine, "/drives list")
        assert said == "このグラフにドライブはありません。"
