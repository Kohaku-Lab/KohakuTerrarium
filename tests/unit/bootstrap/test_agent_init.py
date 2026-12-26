"""What a creature is assembled of, for what its config, its model and its packages say."""

import sys

import pytest

from kohakuterrarium.bootstrap import agent_init, plugins
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import (
    AgentConfig,
    SubAgentConfigItem,
    ToolConfigItem,
)
from kohakuterrarium.core.session import Session
from kohakuterrarium.modules.plugin.base import BasePlugin, ToolVisibility
from kohakuterrarium.modules.tool.function import tool
from kohakuterrarium.modules.user_command.aggregate import UserCommandCollisionError
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.packages.locations import packages_dir
from kohakuterrarium.skills import Skill
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.output import OutputRecorder


@pytest.mark.usefixtures("native_image_gen")
@pytest.mark.parametrize(
    ("provider", "offered", "listed", "refused", "there"),
    [
        # A tool that runs at the provider needs a provider that has it.
        ("openai", [], ["image_gen", "bash"], [], {"bash"}),
        ("codex", [], ["image_gen"], [], {"image_gen"}),
        # What the provider offers comes by itself, under the name of today.
        ("codex", ["image_gen"], [], [], {"image_gen"}),
        (
            "grok-subscription",
            ["grok_image_gen", "video_gen"],
            [],
            [],
            {"image_gen", "video_gen"},
        ),
        ("codex", ["image_gen"], [], ["image_gen"], set()),
        ("codex", ["no_such_tool"], [], [], set()),
    ],
)
async def test_the_tools_of_a_provider(provider, offered, listed, refused, there):
    model = ScriptedLLM()
    model.provider_name, model.provider_native_tools = provider, frozenset(offered)
    config = AgentConfig(
        name="a",
        tools=[ToolConfigItem(name=name) for name in listed],
        disable_provider_tools=refused,
    )
    agent = await Agent.build(config, llm=model, io="headless")
    asked_about = {"image_gen", "video_gen", "bash", "no_such_tool"}
    assert asked_about & set(agent.registry.list_tools()) == there


@pytest.mark.usefixtures("native_image_gen")
async def test_an_offered_tool_keeps_what_the_config_says_of_it():
    model = ScriptedLLM()
    model.provider_name = "codex"
    model.provider_native_tools = frozenset({"image_gen"})
    listed = ToolConfigItem(name="image_gen", options={"request_replay": "forbid"})
    config = AgentConfig(name="a", tools=[listed])
    agent = await Agent.build(config, llm=model, io="headless")
    assert agent.registry.get_tool("image_gen").config.request_replay == "forbid"


async def test_a_format_nobody_knows_is_the_one_of_brackets():
    pinged = []

    @tool
    def ping() -> str:
        """Ping."""
        pinged.append(1)
        return "pong"

    config = AgentConfig(name="a", tool_format="yodel")
    model = ScriptedLLM(["[/ping][ping/]", "done"])
    async with await Agent.build(config, llm=model, io="headless", tools=[ping]) as a:
        await a.run("go")
    assert pinged == [1]


class _PlainInput:
    """An input of somebody else that knows nothing of commands."""

    async def start(self): ...

    async def stop(self): ...

    async def get_input(self):
        return None


@pytest.mark.parametrize("own_input", [None, _PlainInput()], ids=["KT's", "another"])
async def test_a_typed_line_is_a_command_or_a_skill_with_any_input(
    monkeypatch, own_input
):
    monkeypatch.setenv("LC_ALL", "de_DE.UTF-8")
    screen, model = OutputRecorder(), ScriptedLLM(["reviewed"])
    agent = await Agent.build(
        AgentConfig(name="a"),
        llm=model,
        io="none",
        input_module=own_input,
        output_module=screen,
    )
    agent.skills.add(Skill(name="deploy", description="d", body="x", enabled=False))
    agent.skills.add(Skill(name="review", description="d", body="HOW TO REVIEW"))

    def told(kind):
        return [a.detail for a in screen.activities if a.activity_type == kind]

    async with agent:
        await agent.inject_input("/memory")
        # In the language of who typed it.
        assert told("command_result") == ["Das Gedächtnis ist leer"]
        await agent.inject_input("/deploy")
        assert len(told("command_error")) == 1 and model.call_count == 0
        await agent.inject_input("/review the roof")
    assert "HOW TO REVIEW" in model.last_user_message
    assert "the roof" in model.last_user_message


class _OnlyCritic(BasePlugin):
    name = "only_critic"

    def get_tool_visibility(self, context):
        return ToolVisibility(allowed_subagents=frozenset({"critic"}))


@pytest.mark.parametrize(
    ("options", "plugins", "listed"),
    [
        ({"tool_format": "bracket"}, [], ["explore", "critic"]),
        ({"tool_format": "bracket"}, [_OnlyCritic], ["critic"]),
        ({"tool_format": "native"}, [], []),
        ({"tool_format": "bracket", "include_tools_in_prompt": False}, [], []),
    ],
    ids=["text calls", "one hidden by a plugin", "native calls", "opted out"],
)
async def test_the_prompt_lists_the_subagents_that_no_schema_tells_of(
    tmp_path, options, plugins, listed
):
    names = ("explore", "critic")
    config = AgentConfig(
        name="lead", subagents=[SubAgentConfigItem(name) for name in names], **options
    )
    agent = await Agent.build(
        config,
        llm=ScriptedLLM(["ok"]),
        io="headless",
        plugins=[plugin() for plugin in plugins],
        pwd=str(tmp_path),
    )
    lines = agent.get_system_prompt().splitlines()
    assert [n for n in names if any(f"- {n}:" in line for line in lines)] == listed


class _Prune(BaseUserCommand):
    name, description = "prune", "Cut the hedge"

    async def _execute(self, args, context):
        return UserCommandResult(output="cut")


class _Gardener(BasePlugin):
    name = "gardener"

    def contribute_user_commands(self):
        return {"prune": _Prune()}


async def test_a_screen_hears_which_commands_there_are_after_a_switch():
    agent = await Agent.build(
        AgentConfig(name="a"),
        llm=ScriptedLLM(),
        io="headless",
        plugins=[_Gardener()],
    )
    heard = []
    async with agent:
        agent.add_user_command_listener(lambda commands: heard.append(set(commands)))
        agent.plugins.disable("gardener")
        assert "prune" not in heard[-1] and "clear" in heard[-1]
        agent.plugins.enable("gardener")
        assert "prune" in heard[-1]


@pytest.mark.parametrize("says_so", [False, True])
async def test_a_plugin_replaces_a_command_of_kt_only_when_it_says_so(says_so):
    class Clear(_Prune):
        override = says_so

    class Shadow(BasePlugin):
        name = "shadow"

        def contribute_user_commands(self):
            return {"clear": Clear()}

    def build():
        return Agent.build(
            AgentConfig(name="a"), llm=ScriptedLLM(), io="headless", plugins=[Shadow()]
        )

    if says_so:
        assert type((await build()).list_user_commands()["clear"]) is Clear
    else:
        with pytest.raises(UserCommandCollisionError, match="shadow"):
            await build()


async def test_a_package_brings_commands_and_a_broken_one_is_left_out(monkeypatch):
    monkeypatch.setattr(sys, "path", list(sys.path))
    shed = packages_dir() / "shed"
    shed.mkdir(parents=True)
    (shed / "kohaku.yaml").write_text(
        "name: shed\nuser_commands:\n"
        "  - {name: water, module: shed_of_commands, class: Water}\n"
        "  - {name: broken, module: no.such.module, class: Nope}\n",
        encoding="utf-8",
    )
    (shed / "shed_of_commands.py").write_text(
        "from kohakuterrarium.modules.user_command.base import (\n"
        "    BaseUserCommand,\n    UserCommandResult,\n)\n\n\n"
        "class Water(BaseUserCommand):\n"
        '    name, description = "water", "Water the pots"\n\n'
        "    async def _execute(self, args, context):\n"
        '        return UserCommandResult(output=f"watered {args}")\n',
        encoding="utf-8",
    )
    agent = await Agent.build(AgentConfig(name="a"), llm=ScriptedLLM(), io="headless")
    commands = agent.list_user_commands()
    assert "broken" not in commands and "clear" in commands
    done = await commands["water"].execute("the fern", UserCommandContext(agent=agent))
    assert done.output == "watered the fern"


async def test_a_session_that_the_caller_gives_is_the_one_used():
    session = Session(key="shared by two")
    agent = await Agent.build(
        AgentConfig(name="a"), llm=ScriptedLLM(), io="headless", session=session
    )
    assert agent.session is session and agent.scratchpad is session.scratchpad


@pytest.mark.parametrize(
    ("module", "looks"), [(agent_init, "discover_skills"), (plugins, "list_packages")]
)
async def test_a_creature_works_when_what_is_installed_cannot_be_read(
    monkeypatch, module, looks
):
    def broken(*_args, **_kwargs):
        raise OSError("the disk is gone")

    monkeypatch.setattr(module, looks, broken)
    model = ScriptedLLM(["here"])
    async with await Agent.build(AgentConfig(name="a"), llm=model, io="headless") as a:
        assert (await a.run("hello")).text == "here"
