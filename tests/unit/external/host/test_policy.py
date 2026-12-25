"""``external/host/policy.py``: plugin verdicts for built-ins and user approvals."""

import asyncio

import pytest

from kohakuterrarium.builtins.plugins.permgate.plugin import PermGatePlugin
from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from kohakuterrarium.errors import ExternalCreatureUnsupportedError
from kohakuterrarium.external.types import ApprovalOption
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginBlockError
from kohakuterrarium.testing.external import ScriptedExternalCreature

from tests.unit.external.conftest import build, until


class Plain(ScriptedExternalCreature):
    interfaces = frozenset({"converse", "activity"})


class Policy(BasePlugin):
    name = "policy"

    def __init__(self):
        super().__init__()
        self.seen: list[tuple[str, dict]] = []

    async def pre_tool_execute(self, args, **kwargs):
        name = kwargs.get("tool_name")
        self.seen.append((name, dict(args)))
        if name == "bash" and "rm" in args.get("command", ""):
            raise PluginBlockError("destructive command")
        if name == "bash":
            return {**args, "timeout": 5}
        return None


def _answer(creature, action: str) -> None:
    """Reply to the pending interactive event like a UI would."""
    pending = creature.output_router.widgets
    event_id = next(iter(pending.pending_replies))
    creature.output_router.submit_reply(UIReply(event_id=event_id, action_id=action))


class TestPreToolHook:
    async def test_allow_modify_deny(self):
        policy = Policy()
        creature, out = build(
            turns=[
                [
                    ("builtin", "web_fetch", {"url": "u"}, "page"),
                    ("builtin", "bash", {"command": "ls"}, "files"),
                    ("builtin", "bash", {"command": "rm -rf /"}, "never"),
                ]
            ],
            plugins=[policy],
        )
        async with creature:
            await creature.run("x")
        allow, modify, deny = creature.results
        assert (allow.action, allow.args) == ("allow", {"url": "u"})
        assert (modify.action, modify.args) == (
            "modify",
            {"command": "ls", "timeout": 5},
        )
        assert (deny.action, deny.message) == ("deny", "destructive command")
        assert [name for name, _ in policy.seen] == ["web_fetch", "bash", "bash"]
        errors = out.of("tool_error")
        assert [e["error"] for e in errors] == ["destructive command"]

    async def test_no_plugins_allows(self):
        creature, _ = build()
        decision = await creature.host.pre_tool_hook("bash", {"command": "ls"})
        assert decision.action == "allow"

    async def test_permgate_denial_reaches_the_harness(self):
        creature, _ = build(plugins=[PermGatePlugin(gated_tools=["bash"])])
        async with creature:
            hook = asyncio.create_task(
                creature.host.pre_tool_hook("bash", {"command": "ls"})
            )
            await until(lambda: creature.output_router.widgets.pending_replies)
            _answer(creature, "deny")
            decision = await hook
        assert decision.action == "deny" and "blocked by user" in decision.message

    @pytest.mark.parametrize(
        ("options", "command", "action"),
        [
            ({"network": "deny"}, "curl https://example.invalid", "deny"),
            ({"syscall": "pure"}, "ls", "deny"),
            ({"profile": "READ_ONLY"}, "ls", "deny"),
            ({}, "ls", "allow"),
        ],
    )
    async def test_commands_it_runs_itself_obey_the_sandbox(
        self, options, command, action
    ):
        creature, _ = build(plugins=[SandboxPlugin(options)])
        async with creature:
            decision = await creature.host.pre_tool_hook("bash", {"command": command})
        assert decision.action == action

    async def test_undeclared_plugin_hooks_raise(self):
        creature, _ = build(Plain)
        with pytest.raises(ExternalCreatureUnsupportedError, match="plugin_hooks"):
            await creature.host.pre_tool_hook("bash", {})


class TestApproval:
    async def test_the_user_choice_is_returned(self):
        creature, out = build()
        async with creature:
            ask = asyncio.create_task(
                creature.host.request_approval(
                    "Run migration?",
                    "drops a table",
                    ["yes", {"id": "no", "label": "No", "style": "danger"}],
                )
            )
            await until(lambda: creature.output_router.widgets.pending_replies)
            _answer(creature, "yes")
            assert await ask == "yes"
        [confirm] = [e for e in out.events if e.type == "confirm"]
        assert confirm.payload["prompt"] == "Run migration?"
        assert [o["id"] for o in confirm.payload["options"]] == ["yes", "no"]
        assert confirm.payload["default"] == "no"

    async def test_timeout_returns_the_default(self):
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

    async def test_bad_options_and_undeclared_approvals(self):
        creature, _ = build()
        with pytest.raises(ValueError, match="at least one"):
            await creature.host.request_approval("t", "d", [])
        plain, _ = build(Plain)
        with pytest.raises(ExternalCreatureUnsupportedError, match="approvals"):
            await plain.host.request_approval("t", "d", ["ok"])
