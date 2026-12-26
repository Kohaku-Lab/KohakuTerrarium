"""Unit tests for ``modules/ui_owner.py`` — the UI-owner interface."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.trigger_manager import TriggerManager
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.modules.trigger.base import BaseTrigger
from kohakuterrarium.modules.ui_owner import (
    OwnerHasNoUIError,
    OwnerNotLoadedError,
    bind_publisher,
    has_ui,
    owner_call,
    owner_state,
    parse_owner,
    resolve_runtime_owner,
)


class CounterPlugin(BasePlugin):
    name = "counter"

    def ui_state(self):
        return {"count": 0}


class SilentPlugin(BasePlugin):
    name = "silent"


class EchoTool(BaseTool):
    @property
    def tool_name(self):
        return "echo"

    @property
    def description(self):
        return "echo"

    @property
    def execution_mode(self):
        return ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs):
        return ToolResult(output="ok")

    def ui_call(self, action, args, context=None):
        return {"action": action, "args": args, "context": context}


class PingTrigger(BaseTrigger):
    ui_name = "ping"

    async def wait_for_trigger(self):
        return TriggerEvent(type="noop")

    async def ui_state(self):
        return "pong"


async def _noop(*_args, **_kwargs):
    return None


@pytest.fixture
async def agent():
    plugins = PluginManager()
    plugins.register(CounterPlugin())
    plugins.register(SilentPlugin())
    registry = Registry()
    registry.register_tool(EchoTool())
    triggers = TriggerManager(_noop)
    await triggers.add(PingTrigger(), trigger_id="trigger_abc", autostart=False)
    return SimpleNamespace(plugins=plugins, registry=registry, trigger_manager=triggers)


def test_parse_owner():
    assert parse_owner("plugin:budget") == ("plugin", "budget")
    assert parse_owner("package: kt-qqbot ") == ("package", "kt-qqbot")
    for bad in ("budget", "gadget:x", "plugin:", "", None):
        with pytest.raises(InvalidRequestError):
            parse_owner(bad)


def test_what_an_owner_tells_reaches_the_page_and_the_user_it_names():
    plugin = CounterPlugin()
    plugin.ui_emit("state", "before anybody listens")
    seen = []

    def publish(event, data, user_id=None):
        seen.append((event, data, user_id))

    bind_publisher(plugin, publish)
    plugin.ui_emit("tick", 3)
    plugin.ui_emit("tick", 4, user_id=7)
    assert seen == [("tick", 3, None), ("tick", 4, 7)]

    class Plain:
        """An owner that is no class of KT."""

    plain = Plain()
    bind_publisher(plain, publish)
    plain.ui_emit("x", None)
    assert seen[-1] == ("x", None, None)


async def test_a_tool_and_a_trigger_are_owners_too(agent):
    tool = resolve_runtime_owner(agent, "tool", "echo")
    result = await owner_call(tool, "go", {"a": 1}, context="ctx")
    assert result == {"action": "go", "args": {"a": 1}, "context": "ctx"}
    assert await owner_state(tool) == {}

    trigger = resolve_runtime_owner(agent, "trigger", "trigger_abc")
    assert resolve_runtime_owner(agent, "trigger", "ping") is trigger
    assert await owner_state(trigger) == {"value": "pong"}
    with pytest.raises(InvalidRequestError):
        await owner_call(trigger, "x", {})


async def test_missing_disabled_and_ui_less_owners(agent):
    silent = resolve_runtime_owner(agent, "plugin", "silent")
    assert not has_ui(silent)
    with pytest.raises(OwnerHasNoUIError):
        await owner_state(silent)
    with pytest.raises(OwnerHasNoUIError):
        await owner_call(silent, "x", {})

    agent.plugins.disable("counter")
    with pytest.raises(OwnerNotLoadedError):
        resolve_runtime_owner(agent, "plugin", "counter")
    for kind, name in (("plugin", "nope"), ("tool", "nope"), ("trigger", "nope")):
        with pytest.raises(OwnerNotLoadedError):
            resolve_runtime_owner(agent, kind, name)
    with pytest.raises(OwnerNotLoadedError):
        resolve_runtime_owner(SimpleNamespace(), "plugin", "counter")
