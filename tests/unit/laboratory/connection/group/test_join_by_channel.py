"""A creature pulled to a channel of another session: who is on the channel after it."""

from contextlib import asynccontextmanager

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2 import topology
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.machines.answers import TerrariumBroadcastAdapter
from kohakuterrarium.machines.answers.terrarium import listeners
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.terrarium.attention.hearers import listeners_of
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.cluster import cluster_groups
from kohakuterrarium.terrarium.session.unload import unload_session_graph
from tests.helpers.machines.two_workers import read_by, two_workers
from tests.helpers.waiting import wait_until
from tests.unit.laboratory.connection.group.test_group_changes_across import say

pytestmark = pytest.mark.timeout(60)


@asynccontextmanager
async def _page():
    """Two sessions, each with somebody whom nobody pulls first in it."""
    async with two_workers() as (service, engines, _w1, _w2):
        app = FastAPI()
        app.dependency_overrides[get_service] = lambda: service
        app.include_router(topology.router, prefix="/topology")
        transport = httpx.ASGITransport(app=app)
        engines["_host"] = service.local.engine

        async def add(name, node, graph_id=None):
            info = await service.add_creature(
                AgentConfig(name=name), on_node=node, graph_id=graph_id, enroll=True
            )
            return engines[node].get_creature(info.creature_id)

        async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
            yield service, http, add


async def _on(service, channel):
    """Who sends and who listens on a channel, by name."""
    rows = await service.list_creatures()
    return (
        sorted(one.name for one in rows if channel in one.send_channels),
        sorted(one.name for one in rows if channel in one.listen_channels),
    )


async def _pull(http, docs, creature, direction):
    return await http.post(
        f"/topology/{docs}/merge/{creature.graph_id}",
        params={
            "channel": "docs",
            "creature": creature.creature_id,
            "direction": direction,
        },
    )


@pytest.mark.parametrize("direction", ["send", "listen"])
@pytest.mark.parametrize(
    "theirs, own", [("w1", "w1"), ("w1", "w2"), ("_host", "w1"), ("w1", "_host")]
)
async def test_only_the_creature_that_was_pulled_is_on_the_channel(
    theirs, own, direction
):
    async with _page() as (service, http, add):
        lead = await add("lead", theirs)
        docs = lead.graph_id
        scout = await add("scout", theirs, docs)
        other = await add("other", own)
        pal = await add("pal", own, other.graph_id)
        await service.add_channel(docs, "docs")
        for way in ("send", "listen"):
            await service.wire_creature(docs, scout.creature_id, "docs", way)

        done = await _pull(http, docs, pal, direction)
        assert done.status_code == 200, done.text
        assert done.json() == {"session_id": docs, "merged": True}
        team = record_of(service).team_of(service, docs)
        assert {one.graph_id for one in (lead, scout, other, pal)} <= team
        sends, listens = await _on(service, "docs")
        assert sends == (["pal", "scout"] if direction == "send" else ["scout"])
        assert listens == (["pal", "scout"] if direction == "listen" else ["scout"])

        speaks, hears = (pal, scout) if direction == "send" else (scout, pal)
        await say(speaks, "docs", "the words")
        await wait_until(lambda: "the words" in read_by(hears), timeout=10)
        assert not any("the words" in read_by(one) for one in (lead, other))

        # The other way is one more pull, in what is one session now.
        rest = "listen" if direction == "send" else "send"
        again = await _pull(http, docs, pal, rest)
        assert again.json() == {"session_id": docs, "merged": False}
        assert await _on(service, "docs") == (["pal", "scout"], ["pal", "scout"])


async def test_a_session_with_a_part_on_the_machine_of_the_creature_is_joined_there():
    async with _page() as (service, http, add):
        lead, scout = await add("lead", "w1"), await add("scout", "w2")
        await service.connect(lead.creature_id, scout.creature_id, channel="news")
        docs = lead.graph_id
        await service.add_channel(docs, "docs")
        await service.wire_creature(docs, lead.creature_id, "docs", "listen")
        other = await add("other", "w2")
        pal = await add("pal", "w2", other.graph_id)

        done = await _pull(http, docs, pal, "send")
        assert done.status_code == 200, done.text
        assert pal.graph_id == other.graph_id == scout.graph_id
        assert await _on(service, "docs") == (["pal"], ["lead"])
        await say(pal, "docs", "the words")
        await say(lead, "news", "the news")
        await wait_until(lambda: "the words" in read_by(lead), timeout=10)
        await wait_until(lambda: "the news" in read_by(scout), timeout=10)
        assert not any("the words" in read_by(one) for one in (scout, other))


@pytest.mark.parametrize("own", ["w1", "w2"])
async def test_what_cannot_be_joined_changes_neither_session(own):
    async with _page() as (service, http, add):
        lead, pal = await add("lead", "w1"), await add("pal", own)
        docs, before = lead.graph_id, pal.graph_id
        missing = await _pull(http, docs, pal, "send")
        assert missing.status_code == 400 and "'docs' not in session" in missing.text
        await service.add_channel(docs, "docs")
        half = await http.post(
            f"/topology/{docs}/merge/{before}", params={"creature": pal.creature_id}
        )
        assert half.status_code == 400
        # Its own channel of that name is another one, with members of its own.
        await service.add_channel(before, "docs")
        both = await _pull(http, docs, pal, "send")
        assert both.status_code == 400 and "docs" in both.text
        assert record_of(service).team_of(service, docs) == {docs}
        assert pal.graph_id == before
        assert await _on(service, "docs") == ([], [])


@pytest.mark.parametrize("node", ["w1", "w2", "_host"])
async def test_who_is_connected_from_elsewhere_is_told_of_what_was_said(node):
    """Fault: only one that a creature let in heard of the messages from before it."""
    async with _page() as (service, _http, add):
        lead = await add("lead", "w1")
        near = await add("near", "w1", lead.graph_id)
        late = await add("late", node)
        await service.connect(lead.creature_id, near.creature_id, channel="docs")
        for number in range(3):
            await say(lead, "docs", f"word {number}")
        await service.connect(lead.creature_id, late.creature_id, channel="docs")
        await say(lead, "docs", "@late and now this")
        await wait_until(lambda: "and now this" in read_by(late), timeout=10)
        said = read_by(late)
        places = [said.find(f"word {number}") for number in range(3)]
        assert -1 < places[0] < places[1] < places[2] < said.find("and now this")

        # A second line between the two is no new member.
        await service.connect(near.creature_id, late.creature_id, channel="docs")
        await say(near, "docs", "@late one more")
        await wait_until(lambda: "one more" in read_by(late), timeout=10)
        assert read_by(late).count("word 0") == 1

        # Once both lines are gone, so is the team.
        for one in (lead, near):
            await service.disconnect(one.creature_id, late.creature_id, channel="docs")
        assert not cluster_groups(service)


async def test_two_part_and_the_others_go_on_over_the_same_channel():
    async with two_workers() as (service, engines, _w1, _w2):
        ids = {}
        for name, node in (("a", "w1"), ("b", "w2")):
            made = await service.add_creature(AgentConfig(name=name), on_node=node)
            ids[name] = made.creature_id
        for name, node, beside in (("a2", "w1", "a"), ("b2", "w2", "b")):
            graph = engines[node].get_creature(ids[beside]).graph_id
            made = await engines[node].add_creature(AgentConfig(name=name), graph=graph)
            ids[name] = made.creature_id
            await engines[node].enroll_members(graph)
        await service.list_creatures()
        await service.connect(ids["a"], ids["b"], channel="news")
        await service.connect(ids["a2"], ids["b2"], channel="news")
        team = cluster_groups(service)

        await service.disconnect(ids["a"], ids["b"], channel="news")
        assert cluster_groups(service) == team
        sender = engines["w1"].get_creature(ids["a2"])
        await service.send_channel_message(sender.graph_id, "news", "still there")
        hearer = engines["w2"].get_creature(ids["b2"])
        await wait_until(lambda: "still there" in read_by(hearer), timeout=10)

        await service.disconnect(ids["a2"], ids["b2"], channel="news")
        assert not cluster_groups(service)


async def test_two_sessions_of_one_machine_hear_the_same_channel_of_another():
    """Each joins the team and hears it, and goes without the other one."""
    async with two_workers() as (service, engines, _w1, _w2):
        made = {}
        for name, node in (("tom", "w1"), ("lea", "w2"), ("out", "w2")):
            info = await service.add_creature(AgentConfig(name=name), on_node=node)
            made[name] = engines[node].get_creature(info.creature_id)
        tom, lea, out = made.values()
        tim = await engines["w1"].add_creature(
            AgentConfig(name="tim"), graph=tom.graph_id
        )
        await service.list_creatures()
        for sender, hearer in ((tom, lea), (tim, out)):
            await service.connect(
                sender.creature_id, hearer.creature_id, channel="plan"
            )
        whole = {tom.graph_id, lea.graph_id, out.graph_id}
        assert record_of(service).team_of(service, tom.graph_id) == whole

        async def both_hear(text):
            await service.send_channel_message(tom.graph_id, "plan", text)
            for one in (lea, out):
                await wait_until(lambda: text in read_by(one), timeout=10, what=text)
                assert read_by(one).count(text) == 1
            whole = {tom.graph_id, lea.graph_id, out.graph_id}
            assert record_of(service).team_of(service, tom.graph_id) == whole
            # The page names the team by any of its parts.
            for part in (lea, out):
                said = f"{text}, by {part.name}"
                await service.send_channel_message(part.graph_id, "plan", said)
                for one in (lea, out):
                    await wait_until(lambda: said in read_by(one), timeout=10)
                    assert read_by(one).count(said) == 1

        await both_hear("in two sessions")
        kim = await engines["w1"].add_creature(AgentConfig(name="kim"))
        await service.list_creatures()
        near = tom.creature_id, kim.creature_id
        await service.connect(*near, channel="near")
        assert tom.graph_id == kim.graph_id
        await both_hear("of a merged session")
        await service.disconnect(*near, channel="near")
        assert tom.graph_id != kim.graph_id
        await both_hear("of one that split")
        await service.leave()
        await service.come_back()
        await service.list_creatures()
        await both_hear("after tom was away")
        whole = {tom.graph_id, lea.graph_id, out.graph_id}

        await service.disconnect(tom.creature_id, lea.creature_id, channel="plan")
        rest = whole - {lea.graph_id}
        assert record_of(service).team_of(service, tom.graph_id) == rest
        await service.send_channel_message(tom.graph_id, "plan", "to one")
        await service.send_channel_message(out.graph_id, "plan", "to one again")
        await wait_until(lambda: "to one again" in read_by(out), timeout=10)
        assert "to one" not in read_by(lea)

        await service.disconnect(tim.creature_id, out.creature_id, channel="plan")
        assert not cluster_groups(service)
        # Heard again after the last one had gone.
        await service.connect(tom.creature_id, lea.creature_id, channel="plan")
        await service.send_channel_message(tom.graph_id, "plan", "once more")
        await wait_until(lambda: "once more" in read_by(lea), timeout=10)
        assert "once more" not in read_by(out)


@pytest.mark.parametrize("way", ["merged", "one left"])
async def test_what_waits_follows_the_only_session_that_still_hears_it(
    tmp_path, monkeypatch, way
):
    """Fault: a session that was merged away, or left the channel, counted as a second
    hearer of its machine, and what waited for the other was lost with its move."""
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    async with two_workers() as (service, engines, _w1, _w2):
        w1, w2 = engines["w1"], engines["w2"]
        tom = await w2.add_creature(AgentConfig(name="tom"))
        lea, out = [
            await w1.add_creature(AgentConfig(name=name), session=tmp_path / name)
            for name in ("lea.kohakutr", "out.kohakutr")
        ]
        await service.list_creatures()
        for one in (lea, out) if way == "one left" else (lea,):
            await service.connect(tom.creature_id, one.creature_id, channel="plan")
        await service.list_creatures()
        if way == "merged":
            former = lea.graph_id
            await service.connect(out.creature_id, lea.creature_id, channel="side")
            assert lea.graph_id != former
        else:
            await service.disconnect(tom.creature_id, out.creature_id, channel="plan")
        team = {tom.graph_id, lea.graph_id}
        await wait_until(
            lambda: record_of(service).team_of(service, tom.graph_id) == team,
            timeout=10,
        )
        await service.group.kin.settled()
        graph_id, store = lea.graph_id, w1._session_stores[lea.graph_id]
        await unload_session_graph(w1, graph_id)
        store.close()
        await service.leave()
        await service.send_channel_message(tom.graph_id, "plan", "before the move")

        await resume_session(service, store.path, restore_runs=False)
        here = service.engine
        (graph,) = here._topology.graphs.values()
        assert graph.graph_id == graph_id
        back = here._environments[graph_id].shared_channels.get("plan")
        await here._broadcast_adapter.subscribe_remote(
            "w2", tom.graph_id, "plan", graph_id
        )
        await wait_until(
            lambda: [m.content for m in back.history] == ["before the move"], timeout=10
        )


@pytest.mark.parametrize("first", ["who speaks", "who hears"])
async def test_all_hear_again_whichever_machine_a_new_host_meets_first(
    monkeypatch, first
):
    """The host was started again, and the process of the machine that hears.

    Fault: the one that speaks knew of the first listener only, and the other read what
    was for all much later.
    """
    async with two_workers() as (service, engines, _w1, w2):
        tom = await service.add_creature(AgentConfig(name="tom"), on_node="w1")
        w1 = engines["w1"]

        def known():
            return [one.name for one in listeners_of(w1, tom.graph_id, "plan")]

        hearers = []
        for name in ("lea", "out"):
            info = await service.add_creature(AgentConfig(name=name), on_node="w2")
            await service.connect(tom.creature_id, info.creature_id, channel="plan")
            hearers.append(engines["w2"].get_creature(info.creature_id))
            await wait_until(lambda: "lea" in known(), timeout=10)
            # From now on it is told later than all that follows.
            monkeypatch.setattr(listeners, "TOGETHER_SECONDS", 2.0)
        if first == "who hears":
            await service.leave()
            await service.come_back()
        engines["w2"]._broadcast_adapter.detach()
        TerrariumBroadcastAdapter(engines["w2"], w2)
        service = await service.restart_host()
        await service.group.kin.settled()

        await service.send_channel_message(tom.graph_id, "plan", "all of you")
        for one in hearers:
            await wait_until(lambda: "all of you" in read_by(one), timeout=10)
            assert read_by(one).count("all of you") == 1
        team = record_of(service).team_of(service, tom.graph_id)
        assert team == {tom.graph_id, *(one.graph_id for one in hearers)}
