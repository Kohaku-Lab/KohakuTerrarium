"""What stays a worker's while it is away, and what happens when it is back."""

import asyncio
import json
import threading
import time
from contextlib import asynccontextmanager

import pytest

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.memory.as_user import agent_change_memory
from kohakuterrarium.machines.answers._worker_session import WorkerSessionAttacher
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.machines.answers.terrarium import broadcast
from kohakuterrarium.machines.answers.terrarium.session import (
    TerrariumSessionAdapter,
)
from kohakuterrarium.session.machines.holder import given_to
from kohakuterrarium.session.sync import SessionMirrorWriter
from kohakuterrarium.studio.sessions.rejoined import learn_sessions
from kohakuterrarium.terrarium.multi_node import late
from kohakuterrarium.terrarium.multi_node.channels.reading import cluster_members_for
from kohakuterrarium.terrarium.multi_node.claims import claim_ids
from kohakuterrarium.terrarium.multi_node.cluster import cluster_groups
from kohakuterrarium.terrarium.multi_node.record import held_before, resumed_on
from kohakuterrarium.terrarium.multi_node.routing import resolve_graph_home
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium.service.wire import pack_creature_info
from kohakuterrarium.terrarium.tools.send import SendChannelTool
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from tests.helpers.machines.lab_sockets import Heard
from kohakuterrarium.terrarium.tools.channel import GroupChannelTool
from tests.helpers.machines.two_workers import (
    know_all,
    read_by,
    team_of_two,
    two_workers,
)
from tests.helpers.waiting import wait_for_answer, wait_until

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
        assert cluster_groups(service) == team
        for graph_id in (a.graph_id, b.graph_id):
            assert cluster_members_for(service, graph_id) == [("w2", b.graph_id)]
        [away] = service._record.absent_workers()
        assert (away["node_id"], away["sessions"]) == ("w1", [a.graph_id])
        assert began <= away["last_seen"] <= time.time()
        await service.list_creatures()
        await service.come_back()
        await service.list_creatures()
        await wait_until(lambda: service._cluster_links == links)
        assert cluster_groups(service) == team
        await wait_until(lambda: service._cross_subs == heard)
        assert service._record.absent_workers() == []

        # A graph that ended meanwhile is no part of the team.
        await service.leave()
        await engines["w1"].remove_creature(a.creature_id)
        await service.come_back()
        await service.list_creatures()
        await wait_until(lambda: cluster_groups(service) == {})


async def test_slow_machines_share_after_their_return_what_was_noted_meanwhile(
    monkeypatch,
):
    """Each says late, and so by itself, what it runs, and the team stays in two halves:
    what one half notes never reaches the other."""
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        for node in ("w1", "w2"):
            await learn_sessions(service, node)
        await know_all(service)
        await service.leave()
        service.drop_remote("w2")
        for one, name in ((a, "of a"), (b, "of b")):
            await agent_change_memory(one.agent, name, "FROM AFAR", where="team")

        monkeypatch.setattr(late, "SOON_SECONDS", 0.0)
        await service.come_back()
        service.add_remote("w2")
        for node in ("w1", "w2"):
            await learn_sessions(service, node)
        for one in (a, b):
            await wait_until(
                lambda: one.agent.team_notes.current().keys() == {"of a", "of b"},
                what="the notes of both halves",
            )


def _context(creature):
    return ToolContext(
        agent_name=creature.name,
        creature_id=creature.creature_id,
        session=None,
        working_dir=None,
        environment=creature.agent.environment,
    )


class TwoPairs:
    """``b`` and ``c`` on w2 each have a partner on w1; each side can be connected."""

    def __init__(self, service, engines):
        self.service, self.engines = service, engines
        self.said = 0

    async def start(self):
        self.far_b, self.far_c = await self._add("far_b", "w1"), await self._add(
            "far_c", "w1"
        )
        self.b, self.c = await self._add("b", "w2"), await self._add("c", "w2")
        for far, near in ((self.far_b, self.b), (self.far_c, self.c)):
            for one, other in ((far, near), (near, far)):
                await self.service.connect(
                    one.creature_id, other.creature_id, channel=f"with-{near.name}"
                )

    async def _add(self, name, node):
        info = await self.service.add_creature(AgentConfig(name=name), on_node=node)
        return self.engines[node].get_creature(info.creature_id)

    async def is_back(self):
        await self.service.come_back()
        await learn_sessions(self.service, "w1")
        await self.service.group.kin.settled()

    def teams(self):
        groups = cluster_groups(self.service).values()
        creatures = (self.b, self.c, self.far_b, self.far_c)
        return {
            frozenset(one.name for one in creatures if one.graph_id in ids)
            for ids in groups
        }

    async def are_one_team(self):
        assert self.teams() == {frozenset({"b", "c", "far_b", "far_c"})}
        await self._all_talk()

    async def are_two_teams(self):
        assert self.teams() == {frozenset({"b", "far_b"}), frozenset({"c", "far_c"})}
        await self._all_talk()

    async def _all_talk(self):
        """Each hears its partner once, and nobody else does."""
        await self._talk(self.b, self.far_b, (self.c, self.far_c))
        await self._talk(self.far_b, self.b, (self.c, self.far_c))
        await self._talk(self.c, self.far_c, (self.b, self.far_b))
        await self._talk(self.far_c, self.c, (self.b, self.far_b))

    async def say_all(self):
        """Each says something; the texts, each with who should hear it."""
        both = ((self.b, self.far_b), (self.c, self.far_c))
        ways = [way for pair in both for way in (pair, pair[::-1])]
        return [
            (await self.say(one, min(one.name, other.name, key=len)[-1]), other)
            for one, other in ways
        ]

    async def have_heard(self, texts):
        for text, hearer in texts:
            await wait_until(lambda: text in read_by(hearer), timeout=20, what=text)
            assert read_by(hearer).count(text) == 1
        for one in (self.b, self.c, self.far_b, self.far_c):
            assert "did not reach" not in read_by(one)

    async def _talk(self, sender, hearer, others):
        text = await self.say(sender, min(sender.name, hearer.name, key=len))
        await wait_until(lambda: text in read_by(hearer), what=text)
        assert read_by(hearer).count(text) == 1
        assert not any(text in read_by(other) for other in others)

    async def say(self, sender, pair):
        """Send a new text on the channel of a pair."""
        self.said += 1
        text = f"{sender.name} says {self.said}."
        registry = sender.agent.environment.shared_channels
        await registry.get(f"with-{pair}").send(
            ChannelMessage(
                sender=sender.name, sender_id=sender.creature_id, content=text
            )
        )
        return text


@pytest.fixture
def soon(monkeypatch):
    """What waits for a machine is tried again at once when it is back, and one that is
    silent is not waited for long."""
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.05)
    monkeypatch.setattr(broadcast.TerrariumBroadcastAdapter, "REQUEST_TIMEOUT", 3.0)


@asynccontextmanager
async def two_pairs():
    async with two_workers() as (service, engines, w1, _w2):
        pairs = TwoPairs(service, engines)
        pairs.w1 = w1
        await pairs.start()
        yield pairs


async def _delete_channel(creature, name):
    args = {"action": "delete", "channel": name}
    done = await GroupChannelTool()._execute(args, context=_context(creature))
    assert done.error is None, done.error


@pytest.mark.usefixtures("soon")
@pytest.mark.parametrize("way", ["user", "group tool"])
async def test_what_the_others_join_and_part_while_a_worker_is_away_holds_for_it(way):
    async with two_pairs() as pairs:
        b, c = pairs.b, pairs.c

        async def join():
            await pairs.service.connect(b.creature_id, c.creature_id, channel="near")

        async def part():
            if way == "group tool":
                return await _delete_channel(b, "near")
            await pairs.service.disconnect(b.creature_id, c.creature_id, channel="near")

        for _round in range(2):
            await pairs.service.leave()
            texts = await pairs.say_all()
            await join()
            texts += await pairs.say_all()
            await pairs.is_back()
            await pairs.have_heard(texts)
            await pairs.are_one_team()

            await pairs.service.leave()
            texts = await pairs.say_all()
            await part()
            texts += await pairs.say_all()
            await pairs.is_back()
            await pairs.have_heard(texts)
            await pairs.are_two_teams()

        # What w1 heard of graphs that ended or are another team now is over.
        for far, near in ((pairs.far_b, b), (pairs.far_c, c)):
            links = [
                (row["graph_id"], row["peer_graph_id"])
                for row in await pairs.service.node_call("sessions.bridges", node="w1")
                if row["channel"] == f"with-{near.name}" and row["hears"]
            ]
            assert links == [(far.graph_id, near.graph_id)]

        # A host that starts meanwhile knows of w1 only what w2 tells.
        await pairs.service.leave()
        pairs.service = await pairs.service.restart_host()
        await join()
        await pairs.is_back()
        await pairs.are_one_team()

        await pairs.service.leave()
        pairs.service = await pairs.service.restart_host()
        await part()
        await pairs.is_back()
        await pairs.are_two_teams()


@pytest.mark.usefixtures("soon")
async def test_a_message_under_way_follows_a_graph_that_split_meanwhile(monkeypatch):
    under_way, go_on = threading.Event(), threading.Event()
    with_pictures = broadcast.with_pictures

    def slowly(content, session):
        under_way.set()
        go_on.wait(30)
        return with_pictures(content, session)

    async with two_pairs() as pairs:
        service, b, c = pairs.service, pairs.b, pairs.c
        await service.connect(b.creature_id, c.creature_id, channel="near")
        await service.leave()
        text = await pairs.say(c, "c")
        await _delete_channel(b, "near")
        monkeypatch.setattr(broadcast, "with_pictures", slowly)
        try:
            # It goes out as soon as the line is there, before the host follows.
            service.wire.repair()
            await wait_until(under_way.is_set)
            await service.come_back()
            await learn_sessions(service, "w1")
            await service.group.kin.settled()
        finally:
            go_on.set()
        await pairs.have_heard([(text, pairs.far_c)])


@pytest.mark.usefixtures("soon")
@pytest.mark.parametrize("restarts", [False, True], ids=["same host", "next host"])
async def test_what_a_worker_joins_and_parts_while_it_is_away_holds_when_it_is_back(
    restarts,
):
    async with two_pairs() as pairs:
        far_b, far_c, w1 = pairs.far_b, pairs.far_c, pairs.engines["w1"]

        async def leave():
            await pairs.service.leave()
            await wait_until(lambda: not pairs.w1.link)
            if restarts:
                pairs.service = await pairs.service.restart_host()

        for _round in range(2):
            await leave()
            texts = await pairs.say_all()
            await w1.connect(far_b, far_c, channel="far")
            texts += await pairs.say_all()
            await pairs.is_back()
            await pairs.have_heard(texts)
            await pairs.are_one_team()

            await leave()
            texts = await pairs.say_all()
            await _delete_channel(far_b, "far")
            texts += await pairs.say_all()
            await pairs.is_back()
            await pairs.have_heard(texts)
            await pairs.are_two_teams()


@pytest.mark.usefixtures("soon")
async def test_a_session_that_splits_while_its_worker_is_away_hears_on():
    """Fault: the part that was cut off no longer heard its partner on w2."""
    async with two_workers() as (service, engines, w1, _w2):
        pairs = TwoPairs(service, engines)
        pairs.w1 = w1
        far_b, far_c, b, c = [
            await engines[node].add_creature(AgentConfig(name=name))
            for name, node in (
                ("far_b", "w1"),
                ("far_c", "w1"),
                ("b", "w2"),
                ("c", "w2"),
            )
        ]
        pairs.far_b, pairs.far_c, pairs.b, pairs.c = far_b, far_c, b, c
        await engines["w1"].connect(far_b, far_c, channel="far")
        await service.list_creatures()
        for near, far in ((b, far_b), (c, far_c)):
            for one, other in ((near, far), (far, near)):
                await service.connect(
                    one.creature_id, other.creature_id, channel=f"with-{near.name}"
                )
        await service.leave()
        await engines["w1"].disconnect(far_b, far_c, channel="far")
        assert far_b.graph_id != far_c.graph_id
        await pairs.is_back()
        # What the page asks for all the time.
        for _again in range(2):
            await know_all(service)
        await pairs.are_two_teams()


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
    async with two_workers(beat=1.0) as (service, engines, _w1, _w2):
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
        await wait_until(lambda: "did not reach" in read_by(b))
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
        await wait_until(lambda: "result three" in read_by(a))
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
        saved = mirror.store_for(graph_id)
        saved.meta.update(given_to(saved.load_meta(), "w2", known))
        resumed_on(service, graph_id, "w2", known)
        store.append_event("alice", "text", {"content": "alone"})
        parts = []
        mirror.on_part = parts.append
        await service.come_back()
        await service.list_creatures()
        await wait_until(lambda: not engines["w1"].list_graphs())
        await wait_until(lambda: parts)
        [part] = [mirror.store_for(part_id) for part_id in parts]
        assert contents(part) == ["before", "alone"]
        assert part.load_meta()["part_of"]["session_id"] == graph_id
        assert contents(mirror.store_for(graph_id)) == ["before"]
        files = [one.stem for one in (tmp_path / "mirror").glob("*.kohakutr")]
        assert files == [graph_id]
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
        await wait_until(lambda: not engines["w1"].list_graphs())
        await wait_until(lambda: not service._retiring)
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
        await wait_until(lambda: not engines["w1"].list_graphs())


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
        await wait_until(lambda: not engines["w1"].list_graphs())

        async def home() -> str:
            await restarted.list_creatures()
            return restarted._home[alice.creature_id]

        await wait_for_answer(home, lambda now: now == "w2", what="the later home")
        assert await resolve_graph_home(restarted, alice.graph_id) == "w2"
