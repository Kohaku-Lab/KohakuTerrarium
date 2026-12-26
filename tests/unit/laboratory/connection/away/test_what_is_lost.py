"""What a dead connection takes with it is noticed or sent again."""

import asyncio
import time
from contextlib import closing

import pytest

from kohakuterrarium.api.routes.sessions_v2.topology import send_session_channel
from kohakuterrarium.api.schemas import ChannelSend
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.machines.answers._worker_session import WorkerSessionAttacher
from kohakuterrarium.machines.answers.terrarium.broadcast import (
    TerrariumBroadcastAdapter,
)
from kohakuterrarium.machines.answers.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.sync import SessionMirrorWriter
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.studio.sessions.rejoined import follow_sessions
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from tests.helpers.machines.lab_sockets import Wire, join, laboratory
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
            store.save_channel_message("team", {"content": text, "message_id": text})

        def said(where):
            told = [event["content"] for event in where.get_events("alice")]
            heard = [one["content"] for one in where.get_channel_messages("team")]
            return told if told == heard else (told, heard)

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


async def test_a_channel_message_waits_for_a_machine_that_is_away(monkeypatch):
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    monkeypatch.setattr(TerrariumBroadcastAdapter, "REQUEST_TIMEOUT", 2.0)
    async with laboratory("w1") as (host, w1), Wire(host) as wire:
        w2 = await join(host, "w2", over=wire)
        service = MultiNodeTerrariumService(host=host, engine=Terrarium())
        TerrariumBroadcastAdapter(service.engine, host)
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
                request = ChannelSend(content=text)
                sending = send_session_channel(a.graph_id, "news", request, service)
                answer = await asyncio.wait_for(sending, 5)
                assert (
                    answer.pop("message_id")
                    == shared.get("news").history[-1].message_id
                )
                assert answer.pop("status") == "sent"
                return answer

            assert await send("one") == {}
            news = there.get("news")
            assert [m.content for m in news.history] == ["one"]

            # What was sent but not confirmed is sent again, and counts once.
            take_in = news.send

            async def drop_the_answer(message):
                await take_in(message)
                wire.go_dead()

            news.send = drop_the_answer
            sending = asyncio.create_task(send("two"))
            await wait_until(lambda: len(news.history) == 2)
            news.send = take_in
            wire.cut_at_worker()
            service.drop_remote("w2")
            assert await sending == {"held_for": ["w2"]}
            assert await send("three") == {"held_for": ["w2"]}
            assert await send("four") == {"held_for": ["w2"]}
            assert len(news.history) == 2

            wire.repair()
            await wait_until(lambda: len(news.history) >= 4, timeout=15)
            await asyncio.sleep(0.5)
            assert [m.content for m in news.history] == ["one", "two", "three", "four"]
            assert len({m.message_id for m in news.history}) == 4
            assert await send("five") == {}

            await engines["w2"].remove_creature(b.creature_id)
            assert await send("six") == {"not_delivered_to": ["w2"]}
            assert await send("seven") == {}
        finally:
            await w2.stop()
            for engine in (*engines.values(), service.engine):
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
            registry = meta_for(service)
            for info in (kept, gone):
                row = {"on_node": "w1", "creature_id": info.creature_id}
                registry[info.graph_id] = row
            registry["elsewhere"] = {"on_node": "w9", "creature_id": "x"}
            await engine.remove_creature(gone.creature_id)
            await follow_sessions(service)
            assert set(registry) == {kept.graph_id, "elsewhere"}
        finally:
            await engine.shutdown()


@pytest.mark.parametrize("taken_over", [False, True])
async def test_what_comes_while_the_copy_is_open_elsewhere_loses_nothing(
    tmp_path, taken_over
):
    """Fault: ``kt resume --here`` goes on with a session whose machine still sends its
    last records, and one takes the place of the other in the file."""
    async with laboratory("w1") as (host, worker):
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        engine = Terrarium()
        attacher = WorkerSessionAttacher(engine, worker, session_dir=tmp_path / "w1")
        store = SessionStore(str(tmp_path / "w1" / "s1.kohakutr"))
        store.init_meta("s1", "agent", "/c", "/w", ["alice"])

        def say(where, text):
            where.append_event("alice", "text", {"content": text})

        def said():
            with closing(SessionStore.open_readonly(mirror.path_of("s1"))) as copy:
                return [event["content"] for event in copy.get_events("alice")]

        try:
            engine._session_stores["s1"] = store
            say(store, "there")
            await wait_until(lambda: mirror.path_of("s1").exists() and said())
            here = SessionStore(mirror.path_of("s1"), writer_lock=True)
            if taken_over:
                # The machine sends what it has besides as a part of its own.
                here.meta["on_node"] = "_host"
            say(here, "here")
            here.flush()
            say(store, "the last there")
            await asyncio.sleep(0.5)
            say(here, "and here again")
            here.close(update_status=False)
            told = ["there", "here", "and here again"]
            if not taken_over:
                told.append("the last there")
                await wait_until(lambda: told[-1] in said(), timeout=10)
            assert said() == told
        finally:
            attacher.close_all()
            mirror.close()
            store.close()
            await engine.shutdown()
