"""What the host puts together from its machines, and which of them it asks."""

import pytest

from kohakuterrarium.terrarium.graph.topology import GraphTopology
from kohakuterrarium.terrarium.multi_node.routing import (
    GraphHomeIntegrityError,
    creatures_called,
    creatures_in,
    ids_elsewhere,
)
from kohakuterrarium.terrarium.service.remote import CreatureNotHostedHere

from tests.unit.terrarium.multi_node.test_service import (
    _FakeService,
    _info,
    _make_service,
)

# ── reads with errors ────────────────────────────────────────


class TestReadsErrorPaths:

    async def test_cf4_channel_history_merges_cluster_sides(self):
        """CF-4: channel history is recorded per-member-side.

        Each worker's engine stores its own copy of broadcasts sent on
        its side of the cluster.  ``channel_history`` must merge the
        per-member streams (sorted by timestamp) instead of routing to
        a single resolved home; otherwise the UI shows only half of the
        conversation.
        """
        svc = _make_service()

        class _HistSvc(_FakeService):
            def __init__(self, *, node_id, hist):
                super().__init__(node_id=node_id)
                self._hist = hist

            async def channel_history(self, gid, name, *, limit=None, recorded=False):
                rows = list(self._hist.get((gid, name), []))
                if limit is not None and limit >= 0:
                    rows = rows[-limit:]
                return rows

        svc._remotes["w1"] = _HistSvc(
            node_id="w1",
            hist={
                ("g_a", "ch1"): [
                    {
                        "message_id": "m1",
                        "sender": "u",
                        "content": "a-side",
                        "timestamp": 1.0,
                    }
                ]
            },
        )
        svc._remotes["w2"] = _HistSvc(
            node_id="w2",
            hist={
                ("g_b", "ch1"): [
                    {
                        "message_id": "m2",
                        "sender": "u",
                        "content": "b-side",
                        "timestamp": 2.0,
                    }
                ]
            },
        )
        svc._cluster_links.add(frozenset({("w1", "g_a"), ("w2", "g_b")}))
        merged = await svc.channel_history("g_a", "ch1")
        contents = [m["content"] for m in merged]
        assert contents == ["a-side", "b-side"], merged
        # Non-primary sid yields the same merged stream.
        merged_b = await svc.channel_history("g_b", "ch1")
        assert [m["content"] for m in merged_b] == ["a-side", "b-side"]
        # Dedup by message_id when the same message_id surfaces on both
        # sides (broadcast cross-sub can produce that under replication).
        svc._remotes["w2"]._hist[("g_b", "ch1")] = [
            {"message_id": "m1", "sender": "u", "content": "a-side", "timestamp": 1.0},
            {"message_id": "m2", "sender": "u", "content": "b-side", "timestamp": 2.0},
        ]
        merged = await svc.channel_history("g_a", "ch1")
        assert [m["message_id"] for m in merged] == ["m1", "m2"], merged


# ── _resolve_graph_home ──────────────────────────────────────


class TestResolveGraphHome:

    async def test_duplicate_homes_fail_closed(self):
        # Two workers both report g1 — a create must NOT pick an arbitrary
        # writer; home resolution fails closed with a typed integrity error.
        g = GraphTopology(graph_id="g1", creature_ids=set(), channels={})
        svc = _make_service()
        svc._remotes["w1"] = _FakeService(node_id="w1", graphs=[g])
        svc._remotes["w2"] = _FakeService(node_id="w2", graphs=[g])
        with pytest.raises(GraphHomeIntegrityError):
            await svc._resolve_graph_home("g1")


# ── _route_per_creature retry path ───────────────────────────


class TestRoutingRetry:
    async def test_creature_not_hosted_here_retries(self):
        # ``_home`` is stale — points at w1, but c1 actually lives on
        # w2.  The first routed call hits w1, gets CreatureNotHostedHere,
        # re-resolves via a list_creatures fan-out, and retries on w2.
        svc = _make_service(remote_specs={"w1": [], "w2": [_info("c1")]})
        svc._home["c1"] = "w1"

        async def _boom(cid):
            raise CreatureNotHostedHere("not here")

        svc._remotes["w1"].creature_status = _boom
        out = await svc.creature_status("c1")
        assert out == {"running": True}


# ── runtime_graph_snapshot fan-out ───────────────────────────


class TestRuntimeGraphSnapshot:

    async def test_a_worker_graph_is_named_by_the_host_or_its_creature(self):
        svc = _make_service()

        def graph(graph_id, name, *creatures):
            rows = [{"creature_id": n, "name": n, "is_root": r} for n, r in creatures]
            return {"graph_id": graph_id, "name": name, "creatures": rows}

        async def _snap():
            return {
                "version": 1,
                "graphs": [
                    graph("g1", "g1", ("a", True)),
                    graph("g2", "g2", ("helper", False), ("lead", True)),
                    graph("g3", "Own name", ("c", True)),
                    graph("g4", "g4"),
                ],
            }

        rem = _FakeService(node_id="w1")
        rem.runtime_graph_snapshot = _snap
        svc._remotes["w1"] = rem

        async def broken():
            raise RuntimeError("snap failed")

        svc._remotes["w2"] = _FakeService(node_id="w2")
        svc._remotes["w2"].runtime_graph_snapshot = broken
        svc.set_runtime_graph_meta_lookup(
            lambda gid: {"name": "Meeting notes"} if gid == "g1" else {}
        )
        out = await svc.runtime_graph_snapshot()
        names = {g["graph_id"]: g["name"] for g in out["graphs"]}
        assert names == {
            "g1": "Meeting notes",
            "g2": "lead",
            "g3": "Own name",
            "g4": "g4",
        }


# ── session_attach_policies + wire_creature root ─────────────


class TestWireCreatureAndPolicies:

    async def test_a_team_offers_what_any_of_its_machines_offers(self):
        svc = _make_service()
        for node, graph, offers in (
            ("w1", "ga", ["io", "log"]),
            ("w2", "gb", ["log", "observer"]),
        ):
            one = GraphTopology(graph_id=graph, creature_ids=set(), channels={})
            svc._remotes[node] = _FakeService(node_id=node, graphs=[one])

            async def policies(_sid, offers=offers):
                return offers

            svc._remotes[node].session_attach_policies = policies
        svc._cluster_links.add(frozenset({("w1", "ga"), ("w2", "gb")}))
        assert set(await svc.session_attach_policies("ga")) == {"io", "log", "observer"}


# ── cluster-graph view: cross-node connection = ONE graph in snapshot ─


def test_linked_graphs_are_shown_as_one():
    svc = _make_service()
    ends = [(f"w{n}", f"g{n}") for n in range(1, 5)]
    svc._cluster_links.update({frozenset(ends[:2]), frozenset(ends[1:3])})
    rows = [
        {
            "node_id": node,
            "graph_id": graph,
            "creature_ids": [f"c-{node}"],
            "channels": [{"name": "news"}],
        }
        for node, graph in ends
    ]
    cluster, alone = sorted(svc._fold_clusters(rows), key=lambda g: -len(str(g)))
    assert cluster["is_cluster"] is True
    assert set(cluster["creature_ids"]) == {"c-w1", "c-w2", "c-w3"}
    assert [c["name"] for c in cluster["channels"]] == ["news"]
    members = {(m["node_id"], m["graph_id"]) for m in cluster["members"]}
    assert members == set(ends[:3])
    assert alone["graph_id"] == "g4"


# ── list_creatures resilience — the "offline cascade" bug ─────────────


class TestWhoIsAsked:
    """A lookup of one graph or name goes to the machine that has it on record."""

    @staticmethod
    async def _known(**runs):
        """A service that has heard once what its workers run, and who is asked now."""
        svc, asked = _make_service(), []

        class _Counted(_FakeService):
            async def list_creatures(self):
                asked.append(self.node_id)
                if self._creatures is None:
                    raise RuntimeError("no list today")
                return tuple(self._creatures)

        for node, graph in runs.items():
            one = _info(f"cid-{node}", name=f"name-{node}", graph_id=graph)
            svc._remotes[node] = _Counted(node_id=node, creatures=[one])
        await svc.list_creatures()
        asked.clear()
        return svc, asked

    @pytest.mark.parametrize(
        "now_at_w1, graph, asked, found",
        [
            ("g1", "g1", ["w1"], ["cid-w1"]),
            # It went on under another id, maybe elsewhere.
            ("g9", "g1", ["w1", "w2", "w3"], []),
            ("g1", "new", ["w1", "w2", "w3"], []),
            # Its machine does not answer, which says nothing about the others.
            (None, "g1", ["w1"], []),
        ],
    )
    async def test_for_a_graph(self, now_at_w1, graph, asked, found):
        svc, heard = await self._known(w1="g1", w2="g2", w3="g3")
        moved = _info("cid-w1", graph_id=now_at_w1 or "")
        svc._remotes["w1"]._creatures = [moved] if now_at_w1 else None
        there = await creatures_in(svc, {graph})
        assert [one.creature_id for one in there] == found
        assert sorted(heard) == asked

    async def test_for_a_graph_of_a_machine_that_is_away(self):
        svc, heard = await self._known(w1="g1", w2="g2")
        svc._record.away["g1"] = ("w1", "g1")
        del svc._remotes["w1"]
        assert await creatures_in(svc, {"g1"}) == [] and heard == []

    @pytest.mark.parametrize(
        "name, asked",
        [("name-w2", ["w2"]), ("cid-w2", ["w2"]), ("nobody", ["w1", "w2"])],
    )
    async def test_for_a_name(self, name, asked):
        svc, heard = await self._known(w1="g1", w2="g2")
        there = await creatures_called(svc, name)
        assert [one.creature_id for one in there] == [f"cid-{node}" for node in asked]
        assert sorted(heard) == asked

    async def test_for_the_ids_in_use_only_who_has_said_nothing_yet(self):
        svc, heard = await self._known(w1="g1", w2="g2")
        assert await ids_elsewhere(svc, "w1") == {"cid-w2"} and heard == []
        svc._remotes["w3"] = _FakeService(node_id="w3", creatures=[_info("cid-w3")])
        assert await ids_elsewhere(svc, "w1") == {"cid-w2", "cid-w3"}
        assert heard == []
