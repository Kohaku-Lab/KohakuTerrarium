"""Live channel rename delivery and rollback behaviour."""

import asyncio

import pytest

from kohakuterrarium.errors import ChannelRenameError
from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.trigger_manager import TriggerManager
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.modules.trigger.channel import ChannelTrigger
from kohakuterrarium.terrarium.channels.channels import restore_listen_triggers
from kohakuterrarium.terrarium.channels.rename import rename_live_channel
from kohakuterrarium.terrarium.graph.snapshot import replay, snapshot
from kohakuterrarium.terrarium.tools.send import SendChannelTool
from tests.helpers.waiting import wait_until


async def _pair():
    engine = await (
        TestTerrariumBuilder()
        .with_creature("alice")
        .with_creature("bob")
        .with_connection("alice", "bob", channel="chat")
        .build()
    )
    for creature in engine._creatures.values():
        creature.agent.trigger_manager = TriggerManager(creature.agent._process_event)
        restore_listen_triggers(creature)
    return engine


@pytest.mark.asyncio
async def test_rename_retains_queue_delivery_and_stop_restart(tmp_path):
    engine = await _pair()
    alice, bob = engine.get_creature("alice"), engine.get_creature("bob")
    gid = alice.graph_id
    store = SessionStore(tmp_path / "rename.kohakutr")
    engine._session_stores[gid] = store
    try:
        manager = bob.agent.trigger_manager
        manager._session_store = store
        manager._agent_name = bob.name
        custom = ChannelTrigger(
            channel_name="chat",
            subscriber_id="custom",
            registry=engine.environment(gid).shared_channels,
        )
        await manager.add(custom, trigger_id="custom-watch", autostart=False)
        generated = ChannelTrigger(
            channel_name="chat", registry=engine.environment(gid).shared_channels
        )
        await manager.add(generated, trigger_id="generated-watch")
        assert store.load_triggers("bob")[0]["data"]["channel_name"] == "chat"
        manager.suspend_all()
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        trigger = manager._triggers["channel_bob_chat"]
        channel = engine.environment(gid).shared_channels.get("chat")
        generated._subscription = channel.subscribe("trigger_chat")
        subscription = channel.subscribe("bob_chat")
        trigger._subscription = subscription
        await channel.send(ChannelMessage(sender="alice", content="queued"))
        queue = subscription._queue
        task = manager._tasks.get("channel_bob_chat")
        assert await engine.rename_channel(gid, "chat", "  news  ") == "news"
        assert engine.environment(gid).shared_channels.get("news") is channel
        assert subscription._queue is queue
        assert manager._triggers["channel_bob_news"] is trigger
        assert manager._triggers["custom-watch"] is custom
        assert custom.channel_name == "news"
        assert all(
            row["data"]["channel_name"] == "news" for row in store.load_triggers("bob")
        )
        if task is not None:
            assert manager._tasks["channel_bob_news"] is task
        assert (await subscription.receive(timeout=30)).content == "queued"
        context = ToolContext(
            agent_name="alice",
            creature_id=alice.creature_id,
            session=None,
            working_dir=tmp_path,
            environment=alice.agent.environment,
        )
        sent = await SendChannelTool()._execute(
            {"channel": "news", "message": "after"}, context
        )
        assert not sent.error
        manager.resume_all()
        await wait_until(
            lambda: any(
                "news" in event.content and event.content.endswith("after")
                for event in bob.agent.processed_events
            )
        )
        old = await SendChannelTool()._execute(
            {"channel": "chat", "message": "bad"}, context
        )
        assert "renamed to 'news'" in old.error
        assert [m["content"] for m in store.get_channel_messages("news")] == [
            "queued",
            "after",
        ]
        assert store.get_channel_messages("chat") == []
        assert bob.listen_channels == ["news"]
        assert alice.send_channels == ["news"]
        await manager.stop_all()
        assert "trigger_chat" not in channel._subscribers
        restore_listen_triggers(bob)
        await wait_until(lambda: channel._subscribers)
        await channel.send(ChannelMessage(sender="alice", content="restarted"))
        heard = bob.agent.processed_events
        await wait_until(lambda: any("restarted" in one.content for one in heard))
    finally:
        for creature in engine._creatures.values():
            await creature.agent.trigger_manager.stop_all()
        await engine.shutdown()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "records",
    [
        [{"old": "C", "new": "Z"}, {"old": "A", "new": "C"}],
        [{"old": "A", "new": "B"}, {"old": "X", "new": "A"}, {"old": "A", "new": "C"}],
    ],
)
async def test_send_hint_follows_latest_name_lifetime(tmp_path, records):
    engine = await _pair()
    alice = engine.get_creature("alice")
    gid = alice.graph_id
    store = SessionStore(tmp_path / "hints.kohakutr")
    engine._session_stores[gid] = store
    try:
        await engine.add_channel(gid, "C")
        await engine.add_channel(gid, "Z")
        store.meta["channel_renames"] = records
        registry = engine.environment(gid).shared_channels
        registry._channel_renames = {"A": "Z"}
        context = ToolContext(
            agent_name="alice",
            creature_id=alice.creature_id,
            session=None,
            working_dir=tmp_path,
            environment=alice.agent.environment,
        )
        result = await SendChannelTool()._execute(
            {"channel": "A", "message": "hello"}, context
        )
        assert "renamed to 'C'" in result.error
        store.meta["channel_renames"] = [*records, {"old": "C", "new": "missing"}]
        result = await SendChannelTool()._execute(
            {"channel": "A", "message": "hello"}, context
        )
        assert "was renamed" not in result.error
    finally:
        for creature in engine._creatures.values():
            await creature.agent.trigger_manager.stop_all()
        await engine.shutdown()


@pytest.mark.asyncio
async def test_rename_validation_rollback_and_replay(tmp_path, monkeypatch):
    engine = await _pair()
    gid = engine.get_creature("alice").graph_id
    store = SessionStore(tmp_path / "rename.kohakutr")
    engine._session_stores[gid] = store
    try:
        for invalid in ("", "   ", "a:b", "x" * 65):
            with pytest.raises(ValueError):
                await engine.rename_channel(gid, "chat", invalid)
        with pytest.raises(ChannelRenameError, match="already in use"):
            await engine.rename_channel(gid, "chat", "bob")
        channel = engine.environment(gid).shared_channels.get("chat")
        original_emit = engine._emit

        def fail(event):
            raise RuntimeError("emit failed")

        monkeypatch.setattr(engine, "_emit", fail)
        with pytest.raises(RuntimeError, match="emit failed"):
            rename_live_channel(engine, gid, "chat", "news")
        assert engine.environment(gid).shared_channels.get("chat") is channel
        assert engine.get_creature("bob").listen_channels == ["chat"]
        assert store.load_meta().get("channel_renames", []) == []
        monkeypatch.setattr(engine, "_emit", original_emit)
        await engine.rename_channel(gid, "chat", "news")
        await engine.add_channel(gid, "chat")
        await engine.rename_channel(gid, "news", "final")
        snapshot(engine, gid)
        meta = store.load_meta()
        rebuilt = await _pair()
        try:
            rebuilt_gid = rebuilt.get_creature("alice").graph_id
            rebuilt_store = SessionStore(tmp_path / "rebuilt.kohakutr")
            rebuilt._session_stores[rebuilt_gid] = rebuilt_store
            for key, value in meta.items():
                rebuilt_store.meta[key] = value
            rebuilt_store.meta["channel_renames"] = [
                {"old": "chat", "new": "bob"},
                None,
                {},
                *meta["channel_renames"],
            ]
            saved_triggers = [
                {"id": "timer", "type": "timer", "data": {"interval": 60}}
            ]
            rebuilt_store.save_state("bob", triggers=saved_triggers)
            manager = rebuilt.get_creature("bob").agent.trigger_manager
            manager._session_store = rebuilt_store
            manager._agent_name = "bob"
            await replay(rebuilt, rebuilt_gid)
            await replay(rebuilt, rebuilt_gid)
            assert rebuilt_store.load_triggers("bob") == saved_triggers
            assert (
                rebuilt.environment(
                    rebuilt_gid
                ).shared_channels._replayed_channel_renames
                == 5
            )
            assert set(rebuilt.get_graph(rebuilt_gid).channels) == {"chat", "final"}
            assert rebuilt.get_creature("bob").listen_channels == ["final"]
        finally:
            for creature in rebuilt._creatures.values():
                await creature.agent.trigger_manager.stop_all()
            await rebuilt.shutdown()
    finally:
        for creature in engine._creatures.values():
            await creature.agent.trigger_manager.stop_all()
        await engine.shutdown()
