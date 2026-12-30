"""What a web user types: commands answer, skills and messages stay input."""

import asyncio

import pytest

from kohakuterrarium.builtins.user_commands import list_builtin_user_commands
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    UserCommandResult,
)
from kohakuterrarium.skills import Skill
from kohakuterrarium.studio.node.attach.input_ops import _process_input
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.creature.typed_input import (
    is_typed_command,
    run_typed_command,
    typed_text,
)
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from tests.helpers.packages.git_tree import Tree

LINE = {"type": "text", "text": "/clear"}


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("/clear", "/clear"),
        ([LINE], "/clear"),
        ([{"type": "text", "text": "hello"}], None),
        ([LINE, LINE], None),
        ([LINE, {"type": "image_url", "image_url": {"url": "data:,"}}], None),
        ([{"type": "file", "file": {"path": "/clear"}}], None),
        ([], None),
    ],
)
def test_only_a_lone_slash_line_is_text(content, expected):
    assert typed_text(content) == (content if expected is None else expected)


class _Settings(BaseUserCommand):
    name = "settings"
    aliases = ["prefs"]
    description = "a declared override"

    async def _execute(self, args, context):
        return UserCommandResult(output=f"mine {args}")


@pytest.fixture
async def host(tmp_path):
    # /bud makes a copy of the project that the creature works in.
    project = Tree(tmp_path / "project")
    project.commit(**{"a.txt": "one\n"})
    engine = Terrarium(session_dir=str(tmp_path / "sessions"), pwd=str(project.root))
    config = AgentConfig(name="host", system_prompt="hi", agent_path=tmp_path)
    creature = await engine.add_creature(config, io="none")
    service = LocalTerrariumService(engine)

    async def type_line(text, authority=CommandAuthority()):
        return await run_typed_command(
            creature.agent,
            text,
            creature_id=creature.creature_id,
            authority=authority,
            service=service,
            engine=engine,
        )

    creature.type_line = type_line
    yield creature
    await engine.shutdown()


async def test_every_builtin_command_answers_a_web_user(host):
    answers = {}
    # A stopped creature and a new turn come last.
    names = sorted(list_builtin_user_commands(), key=lambda n: n in ("regen", "stop"))
    for name in names:
        assert is_typed_command(host.agent, f"/{name}")
        frame = await host.type_line(f"/{name}")
        assert frame["type"] == "activity"
        assert frame["activity_type"] in ("command_result", "command_error"), name
        assert frame["command"] == f"/{name}"
        assert frame["detail"].strip(), name
        answers[name] = frame
        if name == "exit":
            assert host.is_running
            assert not host.agent.input.exit_requested
    assert "goes on" in answers["exit"]["detail"] and not answers["exit"]["data"]
    assert "Settings page" in answers["settings"]["detail"]
    assert "/compact" in answers["help"]["detail"]
    assert "Ctrl+" not in answers["help"]["detail"]
    # Clearing asks first and tells the page what to send on a yes.
    assert answers["clear"]["data"]["action_args"] == "--force"
    assert (await host.type_line("/clear --force"))["detail"].startswith(
        "Conversation cleared"
    )


async def test_a_declared_override_and_its_alias_win(host):
    host.agent._extra_user_commands = {"settings": _Settings()}
    host.agent.refresh_user_commands()
    assert (await host.type_line("/settings a"))["detail"] == "mine a"
    assert (await host.type_line("/PREFS b"))["detail"] == "mine b"


async def test_skills_and_unknown_names_stay_input(host):
    agent = host.agent
    for name, enabled in (("tidy", True), ("old", False)):
        skill = Skill(name=name, description=name, body=f"BODY of {name}")
        agent.skills.add(skill)
        (agent.skills.enable if enabled else agent.skills.disable)(name)
    for text in ("/tidy now", "/old", "/tmp/a.txt is empty", "/", "hello", [LINE]):
        assert not is_typed_command(agent, text), text

    seen = []

    async def turn(event, **_):
        seen.append(event.content)
        return True

    agent._process_event = turn
    errors = []
    agent.output_router.notify_activity = lambda kind, detail, metadata=None: (
        errors.append((kind, detail))
    )
    queue = asyncio.Queue()
    for text in ("/tidy now", "/old", "/tmp/a.txt is empty"):
        await _process_input(agent, text, queue, "host", "p")
        assert queue.get_nowait()["type"] == "idle"
    assert len(seen) == 2
    assert "BODY of tidy" in seen[0] and "now" in seen[0]
    assert seen[1] == "/tmp/a.txt is empty"
    assert [kind for kind, _ in errors] == ["command_error"]
    assert "disabled" in errors[0][1]
