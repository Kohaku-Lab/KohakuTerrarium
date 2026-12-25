"""Unit tests for :mod:`kohakuterrarium.studio.sessions.rejoined`."""

import asyncio

from kohakuterrarium.laboratory._internal.client import RequestTimeoutError
from kohakuterrarium.studio.sessions import rejoined
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium.multi_node import late
from kohakuterrarium.terrarium.multi_node.record import HostRecord
from kohakuterrarium.terrarium.service.dto import CreatureInfo
from tests.unit.terrarium.multi_node.test_service import _make_service


def _creature(creature_id: str, graph_id: str, *, privileged: bool = True, **fields):
    return CreatureInfo(
        creature_id=creature_id,
        name=creature_id.split("_")[0],
        graph_id=graph_id,
        is_running=True,
        is_privileged=privileged,
        parent_creature_id=None,
        listen_channels=(),
        send_channels=(),
        **fields,
    )


class _Host:
    """A host whose workers ``desk`` and ``lab-pc`` run ``creatures``."""

    def __init__(self, creatures, facts):
        self.nodes = {"desk", "lab-pc"}
        self._remotes = dict.fromkeys(self.nodes)
        self._record = HostRecord()
        self._creature_name_cache = {
            c.creature_id: {(c.graph_id, node, c.creature_id)} for node, c in creatures
        }
        self.creatures = [c for _node, c in creatures]
        self.facts = facts
        self.bridges = []
        self.local = None
        self._cluster_links = set()
        self._cluster_link_refs = {}
        self._cross_subs = {}
        self.silent = 0
        self.asked = []
        self.team_names = None

    def connected_nodes(self):
        return tuple(self.nodes)

    def unanswered_nodes(self):
        return {"desk": "no answer"} if self.silent > 0 else {}

    def service_for(self, _node):
        return self

    async def get_graph(self, graph_id):
        return next((c for c in self.creatures if c.graph_id == graph_id), None)

    async def list_creatures(self, *, nodes=None):
        self.silent -= 1
        return tuple(self.creatures) if self.silent <= 0 else ()

    async def node_call(self, name, *, node):
        self.asked.append((name, node))
        if name == "sessions.bridges":
            if isinstance(self.bridges, Exception):
                raise self.bridges
            return self.bridges
        if isinstance(self.facts, Exception):
            raise self.facts
        return self.facts


async def test_a_team_is_entered_under_its_own_name_with_its_leader():
    fact = {
        "path": "C:/kt/g1.kohakutr",
        "meta": {
            "terrarium_name": "crew",
            "config_type": "terrarium",
            "conversation_id": "c1",
            "pwd": "D:/work",
            "config_path": "@pkg/crew",
            "created_at": "2026-12-01T00:00:00+00:00",
        },
    }
    team = [_creature("scout_1", "g1", privileged=False), _creature("lead_2", "g1")]
    other = _creature("far_3", "g2")
    host = _Host([*(("desk", c) for c in team), ("lab-pc", other)], {"g1": fact})
    await rejoined.learn_sessions(host, "desk")
    entry = meta_for(host)["g1"]
    assert list(meta_for(host)) == ["g1"]
    assert (entry["name"], entry["kind"]) == ("crew", "terrarium")
    assert (entry["creature_id"], entry["creature_name"]) == ("lead_2", "lead")
    assert entry["creature_ids"] == ["scout_1", "lead_2"]
    assert (entry["on_node"], entry["pwd"]) == ("desk", "D:/work")
    assert entry["created_at"] == "2026-12-01T00:00:00+00:00"
    assert entry["remote_session_path"] == "C:/kt/g1.kohakutr"

    # What the host knows already is not asked for, nor changed.
    entry["name"] = "chosen"
    await rejoined.learn_sessions(host, "desk")
    assert meta_for(host)["g1"]["name"] == "chosen"
    assert [name for name, _node in host.asked] == [
        "sessions.live_facts",
        "sessions.bridges",
    ]


async def test_a_session_that_a_terminal_took_meanwhile_is_left_to_it():
    """The host would show the worker's side alone, and keep nothing of either."""
    host = _Host(
        [("desk", _creature("lead_1", "g1"))], {"g1": {"path": "", "meta": {}}}
    )
    host.asks, host._host, host._retiring = [], host, {}
    host._home = {}

    async def request(**ask):
        host.asks.append((ask["to_node"], ask["type"], ask["body"]["known"]))
        return {}

    host.request = request
    await rejoined.learn_sessions(host, "desk")
    assert list(meta_for(host)) == ["g1"]
    # What `kt resume --here` writes into the file while the machine is away.
    host._record.saved_owner = lambda _graph: "_host"
    host._record.saved_ends = lambda _graph, _node: {"lead": 7}
    await rejoined.learn_sessions(host, "desk")
    await asyncio.gather(*host._retiring.values())
    assert host.asks == [("desk", "set_aside", {"lead": 7})]
    assert not meta_for(host)


def _bridge(peer, peer_graph, channel, *, hears):
    return {
        "graph_id": "g1",
        "peer": peer,
        "peer_graph_id": peer_graph,
        "channel": channel,
        "hears": hears,
    }


async def test_a_session_follows_the_creatures_that_stay_in_it(monkeypatch):
    monkeypatch.setattr(late, "SOON_SECONDS", 0.01)
    team = [_creature("lead_1", "g1"), _creature("scout_2", "g1", privileged=False)]
    host = _make_service({"desk": team})
    desk, asked = host._remotes["desk"], []

    async def facts(name, *, node):
        asked.append(name)
        return {"g1": {}, "g2": {"meta": {"name": "crew · lead"}}}

    host.node_call = facts
    known = meta_for(host)
    known["g1"] = {"on_node": "desk", "creature_id": "lead_1", "name": "crew"}
    known["g1"] |= {"creature_ids": ["lead_1", "scout_2"], "model": "of the lead"}
    known["old"] = {"on_node": "desk", "creature_id": "gone_0"}
    await rejoined.follow_sessions(host)
    assert set(known) == {"g1"} and asked == []

    # The leader goes on elsewhere: a machine that does not answer, is late or still
    # greeted, changes nothing yet.
    desk._creatures = [_creature("lead_1", "g2"), team[1]]
    lists, answers, told = desk.list_creatures, asyncio.Event(), asyncio.Event()
    host.on_machines.append(told.set)

    async def silent():
        raise RequestTimeoutError("no answer")

    async def list_late():
        await answers.wait()
        return await lists()

    for answer in (silent, list_late):
        desk.list_creatures = answer
        await rejoined.follow_sessions(host)
        assert known["g1"]["creature_ids"] == ["lead_1", "scout_2"]
        assert set(known) == {"g1"}
    told.clear()
    answers.set()
    await asyncio.wait_for(told.wait(), 2.0)
    desk.list_creatures = lists
    host._record.joining = {"desk"}
    await rejoined.follow_sessions(host)
    assert set(known) == {"g1"}
    host._record.joining = set()
    await rejoined.follow_sessions(host, nodes={"desk"}, wait=True)
    left, began = known["g1"], known["g2"]
    assert (left["name"], left["creature_id"], left["model"]) == ("crew", "scout_2", "")
    assert (began["name"], began["creature_ids"]) == ("crew · lead", ["lead_1"])


async def test_a_team_whose_session_moved_is_not_joined_again():
    host = _Host([("desk", _creature("a_1", "g1"))], {})
    host._record.saved_owner = {"g1": "desk", "g2": "lab-pc"}.get
    host.bridges = [_bridge("other", "g2", "news", hears=True)]
    await rejoined.learn_sessions(host, "desk")
    assert host._record.links == {}


async def test_a_session_that_ended_meanwhile_is_not_entered():
    host = _Host([("desk", _creature("a_1", "g1"))], {})
    await rejoined.learn_sessions(host, "desk")
    assert meta_for(host) == {}


async def test_an_older_worker_is_known_by_its_creatures():
    host = _Host([("desk", _creature("a_1", "g1"))], RuntimeError("unknown operation"))
    host.bridges = RuntimeError("unknown operation")
    await rejoined.learn_sessions(host, "desk")
    entry = meta_for(host)["g1"]
    assert (entry["name"], entry["on_node"], entry["pwd"]) == ("a", "desk", "")


async def test_a_worker_that_does_not_answer_is_asked_until_it_does_or_leaves(
    monkeypatch,
):
    waits = []

    async def sleep(seconds):
        waits.append(seconds)
        if len(waits) == 5:
            host.nodes.clear()

    monkeypatch.setattr(rejoined.asyncio, "sleep", sleep)
    host = _Host([("desk", _creature("a_1", "g1"))], {"g1": {}})
    host.silent = 3
    await rejoined.learn_sessions(host, "desk")
    assert len(waits) == 2
    assert list(meta_for(host)) == ["g1"]

    waits.clear()
    host = _Host([("desk", _creature("a_1", "g1"))], {"g1": {}})
    host.silent = 99
    await rejoined.learn_sessions(host, "desk")
    assert len(waits) == 5
    assert meta_for(host) == {}
