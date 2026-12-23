"""What stays a worker's while it is away, and what happens when it is back."""

import asyncio
import json
import time
from contextlib import asynccontextmanager

import pytest

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.adapters._worker_session import WorkerSessionAttacher
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.laboratory.adapters.terrarium.session import (
    TerrariumSessionAdapter,
)
from kohakuterrarium.session.sync import SessionMirrorWriter
from kohakuterrarium.terrarium.multi_node.claims import claim_ids
from kohakuterrarium.terrarium.multi_node.cluster import cluster_groups
from kohakuterrarium.terrarium.multi_node.record import held_before, resumed_on
from kohakuterrarium.terrarium.multi_node.routing import resolve_graph_home
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium.service.wire import pack_creature_info
from kohakuterrarium.terrarium.tools.send import SendChannelTool
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from tests.helpers.lab_sockets import Heard
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium.tools.channel import GroupChannelTool
from tests.helpers.two_workers import read_by, team_of_two, two_workers
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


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


def _context(creature):
    return ToolContext(
        agent_name=creature.name,
        creature_id=creature.creature_id,
        session=None,
        working_dir=None,
        environment=creature.agent.environment,
    )


@pytest.mark.parametrize("way", ["user", "group tool"])
async def test_what_the_others_join_and_part_while_a_worker_is_away_holds_for_it(way):
    """``b`` and ``c`` on w2 each have a partner on w1, and are connected and parted."""
    async with two_workers() as (service, engines, _w1, _w2):

        async def start(name, node):
            info = await service.add_creature(AgentConfig(name=name), on_node=node)
            return engines[node].get_creature(info.creature_id)

        far_b, far_c = await start("far_b", "w1"), await start("far_c", "w1")
        b, c = await start("b", "w2"), await start("c", "w2")
        for far, near in ((far_b, b), (far_c, c)):
            for one, other in ((far, near), (near, far)):
                await service.connect(
                    one.creature_id, other.creature_id, channel=f"with-{near.name}"
                )

        async def part():
            if way == "user":
                await service.disconnect(b.creature_id, c.creature_id, channel="near")
                return
            args = {"action": "delete", "channel": "near"}
            done = await GroupChannelTool()._execute(args, context=_context(b))
            assert done.error is None, done.error

        def teams():
            return {frozenset(ids) for ids in cluster_groups(service).values()}

        said = []

        async def talk(sender, hearer, others):
            text = f"{sender.name} says {len(said)}."
            said.append(text)
            channel = f"with-{min(sender.name, hearer.name, key=len)}"
            registry = sender.agent.environment.shared_channels
            await registry.get(channel).send(
                ChannelMessage(
                    sender=sender.name, sender_id=sender.creature_id, content=text
                )
            )
            await wait_until(lambda: text in read_by(hearer), timeout=10, what=text)
            assert read_by(hearer).count(text) == 1
            assert not any(text in read_by(other) for other in others)

        async def is_back():
            await service.come_back()
            await service.list_creatures()
            await service.group.kin.settled()

        async def all_talk():
            await talk(b, far_b, (c, far_c))
            await talk(far_b, b, (c, far_c))
            await talk(c, far_c, (b, far_b))
            await talk(far_c, c, (b, far_b))

        for _round in range(2):
            await service.leave()
            await service.connect(b.creature_id, c.creature_id, channel="near")
            await is_back()
            assert b.graph_id == c.graph_id
            assert teams() == {frozenset(x.graph_id for x in (b, far_b, far_c))}
            await all_talk()

            await service.leave()
            await part()
            await is_back()
            assert b.graph_id != c.graph_id
            assert teams() == {
                frozenset({b.graph_id, far_b.graph_id}),
                frozenset({c.graph_id, far_c.graph_id}),
            }
            await all_talk()

        # What w1 heard of graphs that ended or are another team now is over.
        for far, near in ((far_b, b), (far_c, c)):
            links = [
                (row["graph_id"], row["peer_graph_id"])
                for row in await service.node_call("sessions.bridges", node="w1")
                if row["channel"] == f"with-{near.name}" and row["hears"]
            ]
            assert links == [(far.graph_id, near.graph_id)]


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


async def test_a_sender_is_told_that_a_message_waits_and_that_nobody_listens_any_more(
    monkeypatch,
):
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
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
        await asyncio.sleep(1)
        assert "did not reach" not in read_by(b)
        await engines["w1"].remove_creature(a.creature_id)
        await service.come_back()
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
