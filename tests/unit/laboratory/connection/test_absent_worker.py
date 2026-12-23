"""What stays a worker's while it is away, and what happens when it is back."""

import asyncio
import json
import time
from contextlib import asynccontextmanager

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.adapters._worker_session import WorkerSessionAttacher
from kohakuterrarium.laboratory.adapters.delivery import held
from kohakuterrarium.laboratory.adapters.terrarium.broadcast import (
    TerrariumBroadcastAdapter,
)
from kohakuterrarium.laboratory.adapters.terrarium.output_wire import (
    TerrariumOutputWireAdapter,
)
from kohakuterrarium.laboratory.adapters.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.laboratory.adapters.terrarium.session import (
    TerrariumSessionAdapter,
)
from kohakuterrarium.session.sync import SessionMirrorWriter
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.multi_node.claims import claim_ids
from kohakuterrarium.terrarium.multi_node.cluster import cluster_groups
from kohakuterrarium.terrarium.multi_node.record import held_before, resumed_on
from kohakuterrarium.terrarium.multi_node.routing import resolve_graph_home
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium.service.wire import pack_creature_info
from kohakuterrarium.terrarium.tools.send import SendChannelTool
from tests.helpers.lab_sockets import Heard, Wire, join, laboratory
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


@asynccontextmanager
async def two_workers():
    """A service with an engine on ``w1``, whose line can be cut, and on ``w2``."""
    async with laboratory("w2") as (host, w2), Wire(host) as wire:
        w1 = await join(host, "w1", over=wire)
        coordination = Terrarium()
        service = MultiNodeTerrariumService(host=host, coordination_engine=coordination)
        TerrariumBroadcastAdapter(coordination, host)
        relay = TerrariumOutputWireAdapter(coordination, host)
        relay.set_name_cache(service._creature_name_cache)
        relay.set_cluster_members(lambda one: service._record.team_of(service, one))
        relay.set_is_away(service._record.is_away)
        engines, links = {}, []
        for node in (w1, w2):
            engine = engines[node.client_id] = Terrarium()
            TerrariumRuntimeAdapter(engine, node)
            TerrariumBroadcastAdapter(engine, node)
            TerrariumOutputWireAdapter(engine, node)
            service.add_remote(node.client_id)

        async def leave():
            links.append(w1.link)
            wire.cut_at_worker()
            service.drop_remote("w1")

        async def come_back():
            wire.repair()
            await wait_until(lambda: w1.link not in (0, links[-1]), timeout=10)
            service.add_remote("w1")

        service.leave, service.come_back, service.w2 = leave, come_back, w2
        try:
            yield service, engines, w1, w2
        finally:
            await w1.stop()
            for engine in (*engines.values(), coordination):
                await engine.shutdown()


async def test_a_team_is_one_again_when_its_absent_worker_is_back():
    async with two_workers() as (service, engines, _w1, _w2):
        a = await service.add_creature(AgentConfig(name="a"), on_node="w1")
        b = await service.add_creature(AgentConfig(name="b"), on_node="w2")
        await service.connect(a.creature_id, b.creature_id, channel="news")
        team, links = cluster_groups(service), set(service._cluster_links)
        heard = dict(service._cross_subs)
        assert set(*team.values()) == {a.graph_id, b.graph_id}

        began = time.time()
        await service.leave()
        assert cluster_groups(service) == {}
        [away] = service._record.absent_workers()
        assert (away["node_id"], away["sessions"]) == ("w1", [a.graph_id])
        assert began <= away["last_seen"] <= time.time()
        await service.list_creatures()
        await service.come_back()
        await service.list_creatures()
        assert cluster_groups(service) == team
        assert service._cluster_links == links
        assert service._cross_subs == heard
        assert service._record.absent_workers() == []

        # A graph that ended meanwhile is no part of the team.
        await service.leave()
        await engines["w1"].remove_creature(a.creature_id)
        await service.come_back()
        await service.list_creatures()
        assert cluster_groups(service) == {}


async def test_what_an_absent_worker_runs_stays_its_own_until_the_user_moves_it():
    async with two_workers() as (service, engines, _w1, w2):
        alice = await service.add_creature(AgentConfig(name="alice"), on_node="w1")
        row = pack_creature_info(alice)
        await service.leave()

        w2.unregister_app_extension("terrarium.runtime")
        graph = {"graph_id": alice.graph_id, "creature_ids": [alice.creature_id]}
        answer = {"creatures": [row], "creature_info": row, "graph": graph}
        heard = Heard(w2, "terrarium.runtime", answer)
        assert await service.list_creatures() == ()
        assert alice.creature_id not in service._home
        asked = len(heard.messages)
        with pytest.raises(KeyError, match="w1"):
            await resolve_graph_home(service, alice.graph_id)
        assert len(heard.messages) == asked
        with claim_ids(service) as claim:
            taken = await claim.take("w2", lambda _taken: ())
            assert alice.creature_id in taken
            back = await claim.take("w2", lambda _taken: (), resumes=alice.graph_id)
            assert alice.creature_id not in back

        await service.come_back()
        assert await service.list_creatures() == (alice,)
        assert await resolve_graph_home(service, alice.graph_id) == "w1"

        await service.leave()
        resumed_on(service, alice.graph_id, "w2")
        assert await service.list_creatures() == (alice,)
        assert service._home[alice.creature_id] == "w2"


async def team_of_two(service, engines):
    """``a`` on ``w1`` hears ``b`` on ``w2`` on the channel news."""
    a = await service.add_creature(AgentConfig(name="a"), on_node="w1")
    b = await service.add_creature(AgentConfig(name="b"), on_node="w2")
    await service.connect(b.creature_id, a.creature_id, channel="news")
    return engines["w1"].get_creature(a.creature_id), engines["w2"].get_creature(
        b.creature_id
    )


def read_by(creature):
    """All that the creature's model was given."""
    return str(creature.agent.controller.conversation.to_messages())


async def test_a_sender_is_told_that_a_message_waits_and_that_it_was_given_up(
    monkeypatch,
):
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    monkeypatch.setattr(held, "HOLD_SECONDS", 1.0)
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        context = ToolContext(
            agent_name="b",
            creature_id=b.creature_id,
            session=None,
            working_dir=None,
            environment=b.agent.environment,
        )

        async def send(text):
            args = {"channel": "news", "message": text}
            result = await SendChannelTool()._execute(args, context=context)
            assert result.error is None, result.error
            return json.loads(result.output)

        assert "held_for" not in await send("while you are there")
        await service.leave()
        answer = await send("while you are away")
        assert answer["held_for"] == ["w1"]
        assert "note" in answer
        assert "did not reach" not in read_by(b)
        await wait_until(lambda: "did not reach" in read_by(b), timeout=10)
        assert answer["message_id"] in read_by(b)
        assert "while you are away" in read_by(b)


async def test_the_output_of_a_creature_waits_for_its_absent_target(monkeypatch):
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        await service.list_creatures()

        async def finish_turn(text):
            return await engines["w2"]._output_wire_adapter.forward_event(
                target_name="a",
                event={"content": text, "context": {"source": b.creature_id}},
                source_creature_id=b.creature_id,
                source_graph_id=b.graph_id,
            )

        assert await finish_turn("result one")
        await service.leave()
        assert not await finish_turn("result two")
        assert not await finish_turn("result three")
        await service.come_back()
        await wait_until(lambda: "result three" in read_by(a), timeout=15)
        await asyncio.sleep(0.5)
        told = read_by(a)
        assert [told.count(f"result {n}") for n in ("one", "two", "three")] == [1, 1, 1]
        assert told.index("result two") < told.index("result three")


@asynccontextmanager
async def one_session_on_two_workers(tmp_path):
    """``w1`` runs and records alice and is away; a copy on ``w2`` goes on."""
    async with two_workers() as (service, engines, w1, w2):
        mirror = SessionMirrorWriter(service._host, tmp_path / "mirror")
        attacher = WorkerSessionAttacher(
            engines["w1"], w1, session_dir=tmp_path / "w1", worker_name="w1"
        )
        TerrariumSessionAdapter(engines["w1"], w1, session_attacher=attacher)
        alice = await engines["w1"].add_creature(AgentConfig(name="alice"))
        await attacher.attach(alice.creature_id)
        store = engines["w1"]._session_stores[alice.graph_id]
        try:
            (service.last_seen,) = await service.list_creatures()
            store.append_event("alice", "text", {"content": "before"})
            await wait_until(
                lambda: contents(mirror.store_for(alice.graph_id)) == ["before"]
            )
            await service.leave()
            yield service, engines, mirror, alice, store
        finally:
            attacher.close_all()
            mirror.close()


def contents(store):
    return [
        event["content"]
        for event in store.get_events("alice")
        if event["type"] == "text"
    ]


async def test_the_older_copy_stops_and_keeps_what_it_did_alone(tmp_path, caplog):
    async with one_session_on_two_workers(tmp_path) as (
        service,
        engines,
        mirror,
        alice,
        store,
    ):
        graph_id = alice.graph_id
        known = mirror.store_for(graph_id).event_ends()
        mirror.store_for(graph_id).meta["on_node"] = "w2"
        resumed_on(service, graph_id, "w2", known)
        store.append_event("alice", "text", {"content": "alone"})
        await service.come_back()
        await service.list_creatures()
        await wait_until(lambda: not engines["w1"].list_graphs(), timeout=10)

        def others():
            files = (tmp_path / "mirror").glob("*.kohakutr")
            return [one.stem for one in files if one.stem != graph_id]

        await wait_until(lambda: len(others()) == 1, timeout=10)
        [copy_id] = others()
        saved = mirror.store_for(copy_id)
        await wait_until(lambda: contents(saved) == ["before", "alone"], timeout=10)
        meta = saved.load_meta()
        assert (meta["name"], meta["session_id"]) == ("alice (w1)", copy_id)
        assert meta["on_node"] == "w1"
        assert meta["lineage"]["fork"]["parent_session_id"] == graph_id
        original = mirror.store_for(graph_id)
        assert contents(original) == ["before"]
        assert meta["conversation_id"] != original.meta["conversation_id"]
        assert not meta["conversation_open"]
        assert meta["lifecycle"]["live"] is False
        assert meta["lifecycle"]["stop_reason"] == "user"
        assert f"stopping session {graph_id} here" in caplog.text
        assert "the user resumed it on machine w2" in caplog.text
        assert await service.list_creatures() == ()


async def test_an_older_copy_that_did_nothing_alone_leaves_nothing(tmp_path):
    async with one_session_on_two_workers(tmp_path) as (
        service,
        engines,
        mirror,
        alice,
        store,
    ):
        known = mirror.store_for(alice.graph_id).event_ends()
        resumed_on(service, alice.graph_id, "w2", known)
        await service.come_back()
        await service.list_creatures()
        await wait_until(lambda: not engines["w1"].list_graphs(), timeout=10)
        await wait_until(lambda: not service._retiring, timeout=10)
        files = [one.stem for one in (tmp_path / "mirror").glob("*.kohakutr")]
        assert files == [alice.graph_id]


async def test_no_copy_is_stopped_while_its_session_is_being_resumed(tmp_path):
    async with one_session_on_two_workers(tmp_path) as (
        service,
        engines,
        _mirror,
        alice,
        _store,
    ):
        graph_id = alice.graph_id
        resumed_on(service, graph_id, "w2")
        before = held_before(service, graph_id)
        with claim_ids(service) as claim:
            await claim.take("w1", lambda _taken: (), resumes=graph_id)
            await service.come_back()
            assert await service.list_creatures() == ()
            assert not service._retiring
            assert held_before(service, graph_id) == before
        assert engines["w1"].get_creature(alice.creature_id).is_running

        # The resume failed, so w2 still has it and the copy of w1 stops.
        await service.list_creatures()
        await wait_until(lambda: not engines["w1"].list_graphs(), timeout=10)


async def test_the_saved_session_tells_which_copy_goes_on(tmp_path):
    """A host that started again knows of a move only from its saved session."""
    async with one_session_on_two_workers(tmp_path) as (
        service,
        engines,
        mirror,
        alice,
        _store,
    ):
        (info,) = engines["w1"].list_creatures()
        row = pack_creature_info(service.last_seen)
        assert row["creature_id"] == info.creature_id
        service.w2.unregister_app_extension("terrarium.runtime")
        graph = {"graph_id": alice.graph_id, "creature_ids": [alice.creature_id]}
        Heard(service.w2, "terrarium.runtime", {"creatures": [row], "graph": graph})
        mirror.store_for(alice.graph_id).meta["on_node"] = "w2"
        service._host.unregister_app_extension("terrarium.stream")
        restarted = MultiNodeTerrariumService(host=service._host)
        restarted._record.saved_owner = mirror.owner_of
        await service.come_back()
        for name in ("w1", "w2"):
            restarted.add_remote(name)
        for _ in range(2):
            await restarted.list_creatures()
        await wait_until(lambda: not engines["w1"].list_graphs(), timeout=10)
        await restarted.list_creatures()
        assert restarted._home[alice.creature_id] == "w2"
        assert await resolve_graph_home(restarted, alice.graph_id) == "w2"
