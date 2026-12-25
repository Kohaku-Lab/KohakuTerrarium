"""``external/host/policy.py``: plugin verdicts for built-ins and user approvals."""

import asyncio

import pytest

from kohakuterrarium.builtins.plugins.permgate.plugin import PermGatePlugin
from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from kohakuterrarium.errors import ExternalCreatureUnsupportedError
from kohakuterrarium.external.types import ApprovalOption
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginBlockError
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput

from tests.helpers.waiting import wait_until
from tests.unit.external.conftest import Plain, build


async def _asked(creature):
    """Wait until the user is asked something; return the id of the question."""
    pending = creature.output_router.widgets
    await wait_until(lambda: pending.pending_replies, what="question")
    return next(iter(pending.pending_replies))


async def _answer(creature, action: str) -> None:
    """Reply to the pending interactive event like a UI would."""
    event_id = await _asked(creature)
    creature.output_router.submit_reply(UIReply(event_id=event_id, action_id=action))


async def test_plugins_allow_modify_and_deny_a_builtin_tool():
    class Policy(BasePlugin):
        name = "policy"

        async def pre_tool_execute(self, args, **kwargs):
            if kwargs["tool_name"] != "bash":
                return None
            if "rm" in args["command"]:
                raise PluginBlockError("destructive command")
            return {**args, "timeout": 5}

    creature, out = build(
        turns=[
            [
                ("builtin", "web_fetch", {"url": "u"}, "page"),
                ("builtin", "bash", {"command": "ls"}, "files"),
                ("builtin", "bash", {"command": "rm -rf /"}, "never"),
            ]
        ],
        plugins=[Policy()],
    )
    async with creature:
        await creature.run("x")
    allow, modify, deny = creature.results
    assert (allow.action, allow.args) == ("allow", {"url": "u"})
    assert (modify.action, modify.args) == ("modify", {"command": "ls", "timeout": 5})
    assert (deny.action, deny.message) == ("deny", "destructive command")
    assert [e["error"] for e in out.of("tool_error")] == ["destructive command"]


async def test_permgate_denial_reaches_the_harness():
    creature, _ = build(plugins=[PermGatePlugin(gated_tools=["bash"])])
    async with creature:
        hook = asyncio.create_task(
            creature.host.pre_tool_hook("bash", {"command": "ls"})
        )
        await _answer(creature, "deny")
        decision = await hook
    assert decision.action == "deny" and "blocked by user" in decision.message


async def test_the_user_choice_is_returned():
    creature, out = build()
    async with creature:
        ask = asyncio.create_task(
            creature.host.request_approval(
                "Run migration?",
                "drops a table",
                ["yes", {"id": "no", "label": "No", "style": "danger"}],
            )
        )
        await _answer(creature, "yes")
        assert await ask == "yes"
    [confirm] = [e for e in out.events if e.type == "confirm"]
    assert confirm.payload["prompt"] == "Run migration?"
    assert [o["id"] for o in confirm.payload["options"]] == ["yes", "no"]
    assert confirm.payload["default"] == "no"


AGY = [
    {"id": "go", "label": "Allow", "kind": "allow_once"},
    {"id": "stop", "label": "Deny", "kind": "reject_once"},
]


def _about_a_command(creature, call_id: str = "7", **more):
    """The harness asks about its own call of a command."""
    ask = creature.host.request_approval(
        "harness wants to run: ls",
        "raw",
        AGY,
        tool="bash",
        args={"command": "ls"},
        call_id=call_id,
        call_name="run_command",
        **more,
    )
    return asyncio.create_task(ask)


@pytest.mark.parametrize(("action", "chosen"), [("allow_once", "go"), ("deny", "stop")])
async def test_a_question_about_a_call_is_the_one_of_kt(action, chosen):
    creature, out = build()
    async with creature:
        call = {"id": "7", "name": "run_command", "args": {"CommandLine": "ls"}}
        await creature.host.emit_activity("tool_start", call)
        ask = _about_a_command(creature)
        await _answer(creature, action)
        assert await ask == chosen
    [confirm] = [e for e in out.events if e.type == "confirm"]
    said = confirm.payload
    assert (said["tool"], said["args"]) == (
        "bash",
        [{"name": "command", "value": "ls"}],
    )
    assert said["job_id"] == out.of("tool_start")[0]["job_id"]
    offered = [o["id"] for o in said["options"]]
    assert offered[:3] == ["allow_once", "allow_session", "deny"]
    assert "harness" not in str(said)


async def test_a_call_that_was_always_allowed_is_not_asked_about_again():
    creature, out = build()
    async with creature:
        ask = _about_a_command(creature)
        await _answer(creature, "allow_session")
        assert await ask == "go"
        assert await _about_a_command(creature, "8") == "go"
    assert len([e for e in out.events if e.type == "confirm"]) == 1


async def test_nobody_answers_a_question_about_a_call():
    creature, _ = build()
    async with creature:
        assert await _about_a_command(creature, timeout_s=0.01) == "stop"


async def test_the_harness_hears_that_the_user_allowed_this_very_call():
    creature, _ = build(plugins=[PermGatePlugin(gated_tools=["bash"])])
    async with creature:
        command = {"command": "ls"}
        hook = asyncio.create_task(creature.host.pre_tool_hook("bash", command))
        await _answer(creature, "allow_once")
        asked = await hook
        unasked = await creature.host.pre_tool_hook("read", {"path": "a"})
    assert (asked.action, asked.agreed) == ("allow", True)
    assert (unasked.action, unasked.agreed) == ("allow", False)


async def test_the_time_limit_of_a_turn_stands_still_while_the_user_is_asked():
    """The harness asks from a task of its own, outside the turn's."""
    creature, _ = build(turns=[[("wait",), ("text", "done")]])
    async with creature:
        creature.output_router.add_secondary(StreamOutput("web", asyncio.Queue()))
        turn = asyncio.create_task(creature.run("x", timeout=0.5))
        await wait_until(lambda: creature.received, what="harness turn")
        ask = asyncio.create_task(creature.host.request_approval("t", "d", ["ok"]))
        await _asked(creature)
        await asyncio.sleep(0.7)
        assert not turn.done()
        await _answer(creature, "ok")
        await ask
        creature.release()
        assert (await turn).text == "done"


async def test_timeout_returns_the_default():
    creature, _ = build()
    async with creature:
        choice = await creature.host.request_approval(
            "t",
            "d",
            [ApprovalOption("a"), ApprovalOption("b")],
            default="a",
            timeout_s=0.01,
        )
    assert choice == "a"


@pytest.mark.parametrize(
    "cls, ask, error",
    [
        (None, lambda host: host.request_approval("t", "d", []), ValueError),
        (
            Plain,
            lambda host: host.request_approval("t", "d", ["ok"]),
            ExternalCreatureUnsupportedError,
        ),
        (
            Plain,
            lambda host: host.pre_tool_hook("bash", {}),
            ExternalCreatureUnsupportedError,
        ),
    ],
    ids=["no option", "approvals not declared", "plugin hooks not declared"],
)
async def test_a_question_that_cannot_be_put(cls, ask, error):
    creature, _ = build(*([cls] if cls else []))
    with pytest.raises(error):
        await ask(creature.host)


@pytest.mark.parametrize(
    ("options", "command", "action"),
    [
        ({"network": "deny"}, "curl https://example.invalid", "deny"),
        ({"syscall": "pure"}, "ls", "deny"),
        ({"profile": "READ_ONLY"}, "ls", "deny"),
        ({}, "ls", "allow"),
    ],
)
async def test_commands_it_runs_itself_obey_the_sandbox(options, command, action):
    creature, _ = build(plugins=[SandboxPlugin(options)])
    async with creature:
        decision = await creature.host.pre_tool_hook("bash", {"command": command})
    assert decision.action == action
