"""What a dead connection takes with it is noticed or sent again."""

import asyncio
import time
from collections import Counter
from contextlib import closing

import pytest

from kohakuterrarium.api.routes.sessions_v2.topology import send_session_channel
from kohakuterrarium.api.schemas import ChannelSend
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory._internal.client import RequestFailedError
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.machines.answers import _worker_session
from kohakuterrarium.machines.answers._worker_session import WorkerSessionAttacher
from kohakuterrarium.machines.answers.terrarium.broadcast import (
    TerrariumBroadcastAdapter,
)
from kohakuterrarium.machines.answers.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.session import following
from kohakuterrarium.session.drives.changes import tell
from kohakuterrarium.session.drives.migration_lock import drive_sidecar_path
from kohakuterrarium.session.drives.rows import read_drive_rows, row_key
from kohakuterrarium.session.machines.holder import take_from_worker
from kohakuterrarium.session.machines.parts import PART_KEY
from kohakuterrarium.session.mirror import files
from kohakuterrarium.session.state_sync.shelves import DRIVES, SHELVES
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.sync import SessionMirrorWriter
from kohakuterrarium.session.sync.ask import mirror_ends
from kohakuterrarium.session.sync.wire import NAMESPACE
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.studio.sessions.rejoined import follow_sessions
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.utils.file.look import file_key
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


@pytest.mark.parametrize(
    ("taken_over", "host_restarts"),
    [(False, False), (False, True), (True, False), (True, True)],
)
async def test_what_comes_while_the_copy_is_open_elsewhere_loses_nothing(
    tmp_path, monkeypatch, taken_over, host_restarts
):
    """Fault: ``kt resume --here`` goes on with a session whose machine still sends its
    last records, and one takes the place of the other in the file, or comes twice."""
    monkeypatch.setattr(following, "_LAST_RETRY_SECONDS", 0.5)
    drive = row_key("drives", "d")
    async with laboratory() as (host,), Wire(host) as wire:
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        engine = Terrarium()
        worker = await join(host, "w1", over=wire)
        attacher = WorkerSessionAttacher(engine, worker, session_dir=tmp_path / "w1")
        store = SessionStore(str(tmp_path / "w1" / "s1.kohakutr"))
        store.init_meta("s1", "agent", "/c", "/w", ["alice"])
        copy = mirror.path_of("s1")

        def say(where, *texts):
            for text in texts:
                where.append_event("alice", "text", {"content": text})
                if where is store:
                    where.save_channel_message(
                        "team", {"content": text, "message_id": text}
                    )

        def said(path=copy):
            with closing(SessionStore.open_readonly(path)) as saved:
                return [event["content"] for event in saved.get_events("alice")]

        def kept(path=copy):
            """What is no event: a row of each kind, and what a sub-agent said."""
            with closing(SessionStore.open_readonly(path)) as saved:
                return (
                    saved.state.get("alice:triggers"),
                    read_drive_rows(saved, [drive])[1],
                    saved.load_conversation("alice"),
                    saved.load_subagent_conversation("alice", "explore", 0),
                )

        ask, under_way, turned_away = worker.request, Counter(), Counter()

        async def request(**what):
            under_way[what["type"]] += 1
            try:
                answer = await ask(**what)
                turned_away[what["type"]] += "error" in answer
                return answer
            finally:
                under_way[what["type"]] -= 1

        monkeypatch.setattr(worker, "request", request)

        run, closes = SessionStore.run, []

        async def run_until_closed(self, work, *args, **given):
            """Each kind of state is asked for in two steps: the copy closes between them."""
            found = await run(self, work, *args, **given)
            if work in closes:
                closes.remove(work)
                mirror.release("s1")
            return found

        def heard():
            with closing(SessionStore.open_readonly(copy)) as saved:
                return [one["content"] for one in saved.get_channel_messages("team")]

        def part():
            """What the machine recorded besides, by its events and what is known of them."""
            for path in mirror.parts_folder.glob("*.kohakutr"):
                with closing(SessionStore.open_readonly(path)) as saved:
                    known = saved.meta[PART_KEY]["known"]["alice"]
                return said(path)[known:]
            return []

        try:
            engine._session_stores["s1"] = store
            say(store, "there")
            await wait_until(lambda: copy.exists() and said() == ["there"])
            here = SessionStore(copy, writer_lock=True)
            say(store, "then")
            if taken_over:
                # What came before that waits to be written, if the machine still has it.
                await asyncio.sleep(0.3)
                take_from_worker(here.meta, here.opened_ends)
            say(store, "the last there")
            talk = [{"role": "assistant", "content": "I looked."}]
            store.state["alice:triggers"] = [{"trigger_id": "t"}]
            store.save_conversation("alice", talk)
            DRIVES.write(store, drive, {"blob": "{}"})
            tell(file_key(drive_sidecar_path(store.path)), [drive])
            meta = {"status": "done"}
            store.save_subagent("alice", "explore", 0, meta, messages=talk)
            if taken_over or host_restarts:
                await asyncio.sleep(0.5)
            else:
                # All were turned away, the run as often as it is tried in a row, and none
                # is halfway through an answer: each is asked for again from the start.
                kinds = [shelf.type for shelf in SHELVES]
                await wait_until(
                    lambda: all(turned_away[kind] for kind in kinds)
                    and not any(under_way[kind] for kind in kinds)
                    and turned_away["run_piece"] >= 3
                )
                closes += [shelf.takes for shelf in SHELVES]
                monkeypatch.setattr(SessionStore, "run", run_until_closed)
            if host_restarts:
                # The host is still answering this one when it stops.
                asking = asyncio.create_task(mirror_ends(worker, "s1"))
                await asyncio.sleep(0.2)
                wire.cut()
                mirror.close()
                mirror = SessionMirrorWriter(host, tmp_path / "mirror")
            if taken_over:
                say(here, "here", "and here again")
            told = ["there", "then", "the last there"]
            if not taken_over and not host_restarts:
                # Somebody writes after the copy has counted, before it is alone.
                alone, told[1:1] = files.alone_in, ["in between"]

                def after_another(path, *known):
                    monkeypatch.setattr(files, "alone_in", alone)
                    with closing(SessionStore(path, writer_lock=True)) as other:
                        say(other, "in between")
                    return alone(path, *known)

                monkeypatch.setattr(files, "alone_in", after_another)
            if not taken_over and not host_restarts:
                here.close(update_status=False)
            if taken_over and not host_restarts:
                wire.cut()
            if taken_over or host_restarts:
                await wait_until(lambda: "w1" not in host.alive_clients(), timeout=20)
                wire.repair()
                await wait_until(lambda: "w1" in host.alive_clients(), timeout=20)
            if host_restarts:
                await asyncio.gather(asking, return_exceptions=True)
            if host_restarts and not taken_over:
                # Somebody still has the copy when the machine sends all of it again.
                await asyncio.sleep(0.5)
                here.close(update_status=False)
            if taken_over:
                # The machine sends what it has besides as a part of its own.
                attacher.end_graph("s1")
                await wait_until(lambda: len(part()) >= 2, timeout=20)
                assert part() == ["then", "the last there"]
                # It does so while the session goes on here.
                here.close(update_status=False)
                assert said() == ["there", "here", "and here again"]
                return
            await wait_until(lambda: len(said()) >= len(told), timeout=20)
            assert said() == told
            # Each kind is sent again at its own time.
            await wait_until(
                lambda: kept() == kept(store.path) and not closes, timeout=20
            )
            assert all(kept())
            for turn in "abc":
                with closing(SessionStore(copy, writer_lock=True)) as here:
                    say(store, f"there {turn}")
                    await asyncio.sleep(0)
                    say(here, f"here {turn}")
                await wait_until(lambda: f"there {turn}" in said(), timeout=20)
                told += [f"here {turn}", f"there {turn}"]
            assert said() == told
            await wait_until(
                lambda: heard() == [one for one in told if one.startswith("the")],
                timeout=20,
            )
            # Asked while an event before it is turned away, the host counts that one too:
            # what the answer lacks is sent again.
            key, data = f"alice:e{len(told):06d}", {"type": "text", "content": "last"}
            with closing(SessionStore(copy, writer_lock=True)):
                await worker.notify(
                    to_node="_host",
                    namespace=NAMESPACE,
                    type="event",
                    body={"session_id": "s1", "key": key, "data": data},
                )
                asking = asyncio.create_task(mirror_ends(worker, "s1"))
                await asyncio.wait({asking}, timeout=0.3)
            assert (await asking)["alice"][0] == len(told) + 1
            assert said() == [*told, "last"]
        finally:
            attacher.close_all()
            await worker.stop()
            mirror.close()
            store.close()
            await engine.shutdown()


async def test_the_end_of_a_session_is_sent_once_its_copy_is_free(
    tmp_path, monkeypatch
):
    """Fault: the last words of a session came to the host after a restart of the machine
    only, because somebody had the copy open when it ended."""
    monkeypatch.setattr(files, "_PATIENCE_SECONDS", 0.1)
    monkeypatch.setattr(_worker_session, "_AGAIN_SECONDS", (0.05, 0.2))
    async with laboratory() as (host,):
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        engine, worker = Terrarium(), await join(host, "w1")
        attacher = WorkerSessionAttacher(engine, worker, session_dir=tmp_path / "w1")
        store = SessionStore(str(tmp_path / "w1" / "s1.kohakutr"))
        store.init_meta("s1", "agent", "/c", "/w", ["alice"])
        copy, ask, refused = mirror.path_of("s1"), worker.request, []

        def said():
            with closing(SessionStore.open_readonly(copy)) as saved:
                return [event["content"] for event in saved.get_events("alice")]

        async def request(**what):
            try:
                return await ask(**what)
            except RequestFailedError:
                refused.append(what["type"])
                raise

        try:
            engine._session_stores["s1"] = store
            store.append_event("alice", "text", {"content": "first"})
            await wait_until(lambda: copy.exists() and said() == ["first"])
            monkeypatch.setattr(worker, "request", request)
            with closing(SessionStore(copy, writer_lock=True)):
                store.append_event("alice", "text", {"content": "last"})
                attacher.end_graph("s1")
                await wait_until(lambda: refused.count("ends") >= 3, timeout=20)
                # What the host has in memory alone goes with it.
                mirror.close()
                mirror = SessionMirrorWriter(host, tmp_path / "mirror")
            await wait_until(lambda: said() == ["first", "last"], timeout=20)
        finally:
            attacher.close_all()
            await worker.stop()
            mirror.close()
