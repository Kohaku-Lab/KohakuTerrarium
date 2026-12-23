"""UI owners of a creature, asked on this machine and over a link."""

import asyncio
import threading
from dataclasses import asdict
from datetime import date
from types import SimpleNamespace

import pytest

from kohakuterrarium.modules.plugin.base import BasePlugin, PluginContext
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.ui_owner import (
    OwnerArgumentError,
    OwnerFailedError,
    OwnerForbiddenError,
    OwnerNotLoadedError,
    UICallContext,
)
from kohakuterrarium.studio.node.owners import BUS
from kohakuterrarium.terrarium.creature.host_resources import engine_of
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.node_link import WAYS, node_under_test


class Counter(BasePlugin):
    name = "counter"

    def __init__(self):
        super().__init__()
        self.count = 0

    def ui_state(self, context=None):
        if context.user_id == 13:
            raise OwnerForbiddenError("members only")
        return {"count": self.count, "user": context.user_id, "day": date(2026, 12, 23)}

    def ui_call(self, action, args, context=None):
        if action == "add":
            self.count += args["n"]
            self.ui_emit("state", {"count": self.count, "day": date(2026, 12, 23)})
            return self.count
        if action == "folder":
            return context.data_dir.as_posix()
        if action == "explode":
            raise ZeroDivisionError("a bug")
        raise OwnerArgumentError(f"unknown action {action}")


@pytest.fixture(params=WAYS)
async def node(request):
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    agent = engine.get_creature("alice").agent
    agent.plugins = PluginManager()
    agent.plugins.register(Counter())
    async with node_under_test(engine, request.param) as found:
        found.alice = engine.get_creature("alice").creature_id
        yield found


def _context(node, *, user_id=7, owner="plugin:counter"):
    caller = UICallContext(user_id, "", owner, node.alice, True, False)
    return {"context": asdict(caller)}


async def _call(node, action, args=None):
    asked = {**_context(node), "action": action, "args": args or {}}
    return await node.service.node_call("owners.call", asked, creature=node.alice)


async def test_state_and_calls_know_the_caller(node):
    state = await node.service.node_call("owners.state", _context(node))
    assert state == {"count": 0, "user": 7, "day": "2026-12-23"}
    assert await _call(node, "add", {"n": 3}) == 3


async def test_the_data_folder_is_the_one_of_the_creatures_machine(
    node, tmp_path, monkeypatch
):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    alone = tmp_path / "config" / "plugins" / "counter"
    assert await _call(node, "folder") == alone.as_posix()

    node.engine._data_dir = str(tmp_path / "users" / "7")
    user = tmp_path / "users" / "7" / "plugins" / "counter"
    assert await _call(node, "folder") == user.as_posix()
    context = _plugin_context(node)
    assert context.data_dir() == user


def _plugin_context(node):
    agent = node.engine.get_creature("alice").agent
    host = SimpleNamespace(account_dir=engine_of(agent).data_dir)
    return PluginContext(_host_agent=host, _plugin_name="counter")


async def test_refusals_keep_their_meaning(node):
    with pytest.raises(OwnerArgumentError, match="unknown action nope"):
        await _call(node, "nope")
    with pytest.raises(OwnerFailedError, match="ZeroDivisionError: a bug"):
        await _call(node, "explode")
    with pytest.raises(OwnerNotLoadedError):
        await node.service.node_call(
            "owners.state", _context(node, owner="plugin:ghost")
        )
    with pytest.raises(OwnerForbiddenError):
        await node.service.node_stream("owners.events", _context(node, user_id=13))


async def test_pushes_arrive_from_any_thread_until_the_follower_leaves(node):
    stream = await node.service.node_stream("owners.events", _context(node))
    await _call(node, "add", {"n": 2})
    frame = await asyncio.wait_for(anext(stream), 2)
    assert frame == {"event": "state", "data": {"count": 2, "day": "2026-12-23"}}
    plugin = node.engine.get_creature("alice").agent.plugins.get_plugin("counter")
    pushing = threading.Thread(target=plugin.ui_emit, args=("tick", 1))
    pushing.start()
    pushing.join()
    assert await asyncio.wait_for(anext(stream), 2) == {"event": "tick", "data": 1}
    await stream.aclose()
    key = (id(node.engine), "plugin", "counter", node.alice)
    for _ in range(100):
        if not BUS.subscriber_count(key):
            break
        await asyncio.sleep(0.02)
    assert BUS.subscriber_count(key) == 0
