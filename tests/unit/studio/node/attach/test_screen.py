"""The screen of a creature reaches the user from its own node, near or far."""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugins.computer.plugin import ComputerPlugin
from kohakuterrarium.computer.settings import save_settings
from kohakuterrarium.studio.node.attach import screen as module
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.computer.fake_computer import FakePlace
from tests.helpers.machines.node_link import node_under_test


@pytest.fixture
def place(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
    place = FakePlace("desk.one")
    monkeypatch.setattr(ComputerPlugin, "known", lambda self: {place.id: place})
    save_settings({"places": [place.id]})
    return place


@pytest.fixture
async def engine(place, tmp_path):
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    plugin = ComputerPlugin()
    await plugin.on_load(
        SimpleNamespace(
            session_store=None,
            agent_name="alice",
            record_name="alice",
            get_state={}.get,
            set_state=lambda key, value: None,
            creature=SimpleNamespace(called="alice", working_dir=tmp_path),
            model_identity=SimpleNamespace(model=""),
            environment=None,
            host_agent=None,
        )
    )
    enabled = {"computer"}
    engine.get_creature("alice").agent.plugins = SimpleNamespace(
        get_plugin=lambda name: plugin if name == "computer" else None,
        is_enabled=enabled.__contains__,
        enabled=enabled,
    )
    return engine


async def open_stream(node, **args):
    alice = node.engine.get_creature("alice").creature_id
    return await node.service.node_stream(
        "attach.screen", {"creature_id": alice, **args}, creature=alice
    )


async def until(stream, test):
    async with asyncio.timeout(30):
        async for frame in stream:
            if test(frame):
                return frame
    raise AssertionError("the stream ended")


async def test_the_user_sees_and_works_at_the_screen_of_another_machine(engine, place):
    async with node_under_test(engine, "linked") as node:
        stream = await open_stream(node)
        assert stream.setup == {"place": "desk.one", "places": ["desk.one"]}
        await stream.send({"type": "take"})
        frame = await until(stream, lambda frame: frame["type"] == "frame")
        assert bytes(frame["jpeg"]).startswith(b"\xff\xd8")
        step = {"do": "type", "text": "琥珀"}
        await stream.send({"type": "input", "step": step})
        await stream.send({"type": "give_back"})
        await until(stream, lambda frame: frame.get("holder") == "creature")
        assert place.desktop.steps == [step]
        await stream.aclose()


@pytest.mark.parametrize(
    ("way", "why"), [("local", "plugin off"), ("linked", "no place chosen")]
)
async def test_a_creature_without_a_computer_names_no_place(engine, place, way, why):
    plugins = engine.get_creature("alice").agent.plugins
    if why == "plugin off":
        plugins.enabled.clear()
    else:
        plugins.get_plugin("computer").places = lambda: ()
    async with node_under_test(engine, way) as node:
        stream = await open_stream(node)
        assert stream.setup == {"place": "", "places": []}
        assert [frame async for frame in stream] == []
    assert place.screens == []


async def test_a_limited_account_has_no_screen(engine, place, monkeypatch):
    monkeypatch.setattr(module, "current_limits", lambda: object())
    async with node_under_test(engine, "local") as node:
        with pytest.raises(PermissionError, match="limited"):
            await open_stream(node)
    assert place.screens == []
