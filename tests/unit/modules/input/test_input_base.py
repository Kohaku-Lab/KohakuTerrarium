"""What a line that begins with a slash runs."""

import pytest

from kohakuterrarium.modules.input.base import BaseInputModule
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.skills.registry import Skill


class _Input(BaseInputModule):
    """Its picker answers every list with ``picked``."""

    picked = None

    async def get_input(self):
        return None

    async def render_command_data(self, result, command_name):
        return self.picked


def _command(command, *aliases, answer=None):
    class Command(BaseUserCommand):
        name, description = command, "a command"

        async def _execute(self, args, context):
            return answer or UserCommandResult(output=f"{command}({args})")

    Command.aliases = list(aliases)
    return Command()


def _input(*commands, skills=()):
    module = _Input()
    skills = {skill.name: skill for skill in skills}
    agent = type("Agent", (), {"skills": skills})()
    module.set_user_commands(
        {c.name: c for c in commands}, UserCommandContext(agent=agent)
    )
    return module


@pytest.mark.parametrize(
    "line, output, consumed",
    [
        ("just text", None, None),
        ("/help", "help()", True),
        ("/m gpt-5", "model(gpt-5)", True),
        ("/MODEL Claude  Opus", "model(Claude  Opus)", True),
        ("///help x", "help(x)", True),
        ("/unknown", None, None),
        # a command goes before a skill of its name; a skill is a turn of the model
        ("/status", "status()", True),
        ("/review src/", "DO THE REVIEW", False),
    ],
)
async def test_a_line_runs_a_command_or_a_skill_or_is_said(line, output, consumed):
    module = _input(
        _command("help"),
        _command("model", "m", "llm"),
        _command("status"),
        skills=[
            Skill(name="status", description="s", body="skill body"),
            Skill(name="review", description="r", body="DO THE REVIEW"),
        ],
    )
    result = await module.try_user_command(line)
    if output is None:
        assert result is None
    elif consumed:
        assert (result.output, result.consumed) == (output, True)
    else:
        assert output in result.output and "src/" in result.output
        assert result.consumed is False


async def test_a_skill_that_is_off_is_an_error_and_no_message_to_the_model():
    lint = Skill(name="lint", description="lint", body="lint it", enabled=False)
    result = await _input(skills=[lint]).try_user_command("/lint")
    assert result.success is False and result.consumed is True


async def test_what_the_user_picks_replaces_the_list():
    listed = UserCommandResult(output="choose", data={"type": "select"})
    failed = UserCommandResult(error="bad", data={"type": "select"})
    module = _input(_command("model", answer=listed), _command("bad", answer=failed))
    assert await module.try_user_command("/model") is listed
    module.picked = UserCommandResult(output="picked B")
    assert await module.try_user_command("/model") is module.picked
    assert await module.try_user_command("/bad") is failed


async def test_a_command_that_raises_is_an_error():
    broken = _command("boom")
    broken._execute = lambda args, context: 1 / 0
    result = await broken.execute("", UserCommandContext())
    assert (result.success, result.error) == (False, "division by zero")
