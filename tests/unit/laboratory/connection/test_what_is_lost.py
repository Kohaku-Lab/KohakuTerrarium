"""What a dead connection takes with it is noticed or sent again."""

import asyncio
import time

import pytest

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.adapters._worker_session import WorkerSessionAttacher
from kohakuterrarium.laboratory.adapters.terrarium.broadcast import (
    TerrariumBroadcastAdapter,
)
from kohakuterrarium.laboratory.adapters.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.sync import SessionMirrorWriter
from kohakuterrarium.studio.sessions.remote_meta import (
    refresh_all_remote_creature_meta,
)
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.channels.channels import nodes_not_reached
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from tests.helpers.lab_sockets import Wire, join, laboratory
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


async def test_the_copy_gets_what_was_under_way_when_the_connection_died(tmp_path):
    async with laboratory() as (host,), Wire(host) as wire:
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        engine = Terrarium()
        worker = await join(host, "w1", over=wire)
        attacher = WorkerSessionAttacher(engine, worker, session_dir=tmp_path / "w1")
        store = SessionStore(str(tmp_path / "w1" / "s1.kohakutr"))
        store.init_meta("s1", "agent", "/c", "/w", ["alice"])

        def say(text):
            store.append_event("alice", "text", {"content": text})

        def said(where):
            return [event["content"] for event in where.get_events("alice")]

        try:
            engine._session_stores["s1"] = store
            say("before")
            await wait_until(lambda: said(mirror.store_for("s1")) == ["before"])
            wire.go_dead()
            say("the answer")
            say("the end of the turn")
            await asyncio.sleep(0.3)
            wire.cut_at_worker()
            wire.repair()
            # Nothing more is recorded after the loss.
            await wait_until(
                lambda: said(mirror.store_for("s1")) == said(store), timeout=10
            )
            say("after")
            await wait_until(
                lambda: said(mirror.store_for("s1"))
                == ["before", "the answer", "the end of the turn", "after"],
                timeout=10,
            )
        finally:
            attacher.close_all()
            await worker.stop()
            mirror.close()
            store.close()
            await engine.shutdown()


async def test_a_sender_learns_which_machine_did_not_get_a_channel_message():
    async with laboratory("w1", "w2") as (host, w1, w2):
        service = MultiNodeTerrariumService(host=host, coordination_engine=Terrarium())
        TerrariumBroadcastAdapter(service._coordination_engine, host)
        engines = {}
        for name, node in (("w1", w1), ("w2", w2)):
            engines[name] = Terrarium()
            TerrariumRuntimeAdapter(engines[name], node)
            TerrariumBroadcastAdapter(engines[name], node)
            service.add_remote(name)
        try:
            a = await service.add_creature(AgentConfig(name="a"), on_node="w1")
            b = await service.add_creature(AgentConfig(name="b"), on_node="w2")
            await service.connect(a.creature_id, b.creature_id, channel="news")
            shared = engines["w1"]._environments[a.graph_id].shared_channels
            there = engines["w2"]._environments[b.graph_id].shared_channels

            async def send(text):
                message = ChannelMessage(sender="a", content=text)
                await shared.get("news").send(message)
                return await asyncio.wait_for(nodes_not_reached(message), 5)

            assert await send("one") == []
            assert [m.content for m in there.get("news").history] == ["one"]
            await w2.stop()
            await wait_until(lambda: host.alive_clients() == {"w1"})
            assert await send("two") == ["w2"]
            # The subscription outlasts the absence.
            assert await send("three") == ["w2"]
        finally:
            for engine in (*engines.values(), service._coordination_engine):
                await engine.shutdown()


async def test_a_stuck_worker_does_not_hold_up_a_graph_of_another():
    async with laboratory("w1", "w2") as (host, w1, w2):
        service = MultiNodeTerrariumService(host=host)
        engine = Terrarium()
        TerrariumRuntimeAdapter(engine, w1)

        async def never(_message):
            await asyncio.Event().wait()

        w2.register_app_extension("terrarium.runtime", never)
        service.add_remote("w2")
        service.add_remote("w1")
        try:
            alice = await service.add_creature(AgentConfig(name="alice"), on_node="w1")
            began = time.monotonic()
            await service.add_channel(alice.graph_id, "news")
            assert time.monotonic() - began < 2
            names = [c.name for c in await service.list_channels(alice.graph_id)]
            assert "news" in names
        finally:
            await engine.shutdown()


async def test_a_session_its_worker_no_longer_runs_leaves_the_list():
    async with laboratory("w1") as (host, w1):
        service = MultiNodeTerrariumService(host=host)
        engine = Terrarium()
        TerrariumRuntimeAdapter(engine, w1)
        service.add_remote("w1")
        try:
            kept = await service.add_creature(AgentConfig(name="kept"), on_node="w1")
            gone = await service.add_creature(AgentConfig(name="gone"), on_node="w1")
            registry = {
                info.graph_id: {"on_node": "w1", "creature_id": info.creature_id}
                for info in (kept, gone)
            }
            registry["elsewhere"] = {"on_node": "w9", "creature_id": "x"}
            await engine.remove_creature(gone.creature_id)
            await refresh_all_remote_creature_meta(registry, service)
            assert set(registry) == {kept.graph_id, "elsewhere"}
        finally:
            await engine.shutdown()
