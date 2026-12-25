"""Coverage tests for the uncovered branches of
:mod:`kohakuterrarium.terrarium.multi_node.service`.

Reuses :class:`_FakeService` from the sibling ``test_multi_node_service``
module by constructing the service via ``__new__`` and substituting
fake *worker* services for ``_remotes``.
"""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from kohakuterrarium.terrarium.graph.topology import ChannelInfo, GraphTopology
from kohakuterrarium.terrarium.multi_node.routing import (
    creatures_called,
    creatures_in,
    ids_elsewhere,
)

# Re-import fakes from the sibling test module.
from tests.unit.terrarium.multi_node.test_service import (
    _FakeService,
    _give_adapter,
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
        from kohakuterrarium.terrarium.multi_node.routing import (
            GraphHomeIntegrityError,
        )

        g = GraphTopology(graph_id="g1", creature_ids=set(), channels={})
        svc = _make_service()
        svc._remotes["w1"] = _FakeService(node_id="w1", graphs=[g])
        svc._remotes["w2"] = _FakeService(node_id="w2", graphs=[g])
        with pytest.raises(GraphHomeIntegrityError):
            await svc._resolve_graph_home("g1")


# ── _route_per_creature retry path ───────────────────────────


class TestRoutingRetry:
    async def test_creature_not_hosted_here_retries(self):
        from kohakuterrarium.terrarium.service.remote import (
            CreatureNotHostedHere,
        )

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

    async def test_session_attach_policies_unions_cluster_members(self):
        """CF-10: cluster sessions span multiple worker engines; each
        member may advertise its own subset of policies (e.g. one has
        the input module → IO, another has channels → OBSERVER). The
        service MUST union the per-member policy lists rather than
        report only the primary's slice — pre-CF-10 the lab-host UI
        hid toggles the worker actually supported because the host
        engine had nothing to introspect."""
        g_a = GraphTopology(graph_id="ga", creature_ids=set(), channels={})
        g_b = GraphTopology(graph_id="gb", creature_ids=set(), channels={})
        svc = _make_service()
        worker_a = _FakeService(node_id="w1", graphs=[g_a])
        worker_b = _FakeService(node_id="w2", graphs=[g_b])

        async def _policies_a(sid):
            # Worker-A advertises IO + LOG (has input module).
            return ["io", "log", "trace"]

        async def _policies_b(sid):
            # Worker-B advertises OBSERVER + LOG (channels).
            return ["log", "observer", "trace"]

        worker_a.session_attach_policies = _policies_a
        worker_b.session_attach_policies = _policies_b
        svc._remotes["w1"] = worker_a
        svc._remotes["w2"] = worker_b
        # Record the cluster link between the two members so
        # cluster_members_for resolves both.
        svc._cluster_links.add(frozenset({("w1", "ga"), ("w2", "gb")}))

        primary = min("ga", "gb")
        out = await svc.session_attach_policies(primary)
        # Every policy advertised by ANY member must surface — IO
        # (worker-A only) AND OBSERVER (worker-B only). Without CF-10
        # only one side's slice came through.
        assert "io" in out
        assert "observer" in out
        assert "log" in out
        assert "trace" in out


# ── cross-node lazy channel replication on wire_creature ─────────────


class TestCrossNodeChannelReplication:
    """The 'VERY BAD' bug: wiring a creature to a user-named channel that
    lives on a different worker's graph must replicate the channel on
    the target's graph + cross-subscribe — otherwise the channel name
    is meaningless across worker boundaries and the graph editor falls
    back to auto-named ``a_to_b`` channels."""

    async def test_wire_creature_replicates_channel_from_peer_graph(self):
        # w1 hosts graph_a with a channel ``my_channel``; w2 hosts
        # graph_b which does NOT have that channel.  Wiring a creature
        # on w2 to ``my_channel`` should:
        #   1. call w2.add_channel(graph_b, "my_channel")
        #   2. cross-subscribe via the broadcast adapter
        #   3. call w2.wire_creature(graph_b, b, "my_channel", "listen")
        graph_a = GraphTopology(graph_id="g_a", creature_ids={"a"}, channels={})
        graph_b = GraphTopology(graph_id="g_b", creature_ids={"b"}, channels={})
        w1 = _FakeService(
            node_id="w1",
            graphs=[graph_a],
            channels_by_graph={"g_a": [ChannelInfo(name="my_channel")]},
        )
        w2 = _FakeService(
            node_id="w2",
            graphs=[graph_b],
            channels_by_graph={"g_b": []},
        )
        w2.wire_creature = AsyncMock()
        svc = _make_service()
        svc._remotes = {"w1": w1, "w2": w2}
        svc._home = {"a": "w1", "b": "w2"}
        svc._cluster_links.add(frozenset({("w1", "g_a"), ("w2", "g_b")}))

        # Fake broadcast adapter to capture the cross-subscribe call.
        proxy_calls: list[dict] = []

        class _FakeBcast:
            async def proxy_subscribe(self, **kw):
                proxy_calls.append(kw)

        _give_adapter(svc, _FakeBcast())

        await svc.wire_creature("g_b", "b", "my_channel", "listen")

        # 1. channel was replicated on w2's graph_b
        assert any(
            call[:3] == ("add_channel", "g_b", "my_channel") for call in w2.calls
        ), f"add_channel not called on w2 for replication; calls: {w2.calls}"
        # 2. cross-subscribe: w2 (target) subscribes to w1 (source)'s sends
        assert proxy_calls, "no cross-subscribe issued"
        sub = proxy_calls[0]
        assert sub["proxy_node"] == "w2"
        assert sub["peer_node"] == "w1"
        assert sub["graph_id"] == "g_a"
        assert sub["channel"] == "my_channel"
        # 3. cross-sub bookkeeping recorded
        assert svc._cross_subs == {("w2", "w1", "g_a", "my_channel"): {"g_b"}}
        # 4. the actual wire call still went to the target node
        w2.wire_creature.assert_awaited_once_with("g_b", "b", "my_channel", "listen")

    async def test_wire_creature_no_replication_when_channel_already_local(self):
        # The channel is ALREADY on the target's graph — no replication,
        # no cross-subscribe, just the normal wire.
        graph_b = GraphTopology(graph_id="g_b", creature_ids={"b"}, channels={})
        w2 = _FakeService(
            node_id="w2",
            graphs=[graph_b],
            channels_by_graph={"g_b": [ChannelInfo(name="my_channel")]},
        )
        w2.wire_creature = AsyncMock()
        svc = _make_service()
        svc._remotes = {"w2": w2}
        svc._home = {"b": "w2"}

        proxy_calls: list[dict] = []

        class _FakeBcast:
            async def proxy_subscribe(self, **kw):
                proxy_calls.append(kw)

        _give_adapter(svc, _FakeBcast())

        await svc.wire_creature("g_b", "b", "my_channel", "listen")

        # No add_channel for replication, no proxy_subscribe.
        assert not any(
            call[:1] == ("add_channel",) for call in w2.calls
        ), "should not replicate when channel is already on target graph"
        assert proxy_calls == []
        assert svc._cross_subs == {}
        w2.wire_creature.assert_awaited_once()

    async def test_wire_creature_send_direction_subscribes_reverse(self):
        # direction='send' on the cross-node side: the SOURCE node
        # should subscribe to the TARGET node's sends so peer listeners
        # actually hear the new sender.
        graph_a = GraphTopology(graph_id="g_a", creature_ids={"a"}, channels={})
        graph_b = GraphTopology(graph_id="g_b", creature_ids={"b"}, channels={})
        w1 = _FakeService(
            node_id="w1",
            graphs=[graph_a],
            channels_by_graph={"g_a": [ChannelInfo(name="my_channel")]},
        )
        w2 = _FakeService(
            node_id="w2",
            graphs=[graph_b],
            channels_by_graph={"g_b": []},
        )
        w2.wire_creature = AsyncMock()
        svc = _make_service()
        svc._remotes = {"w1": w1, "w2": w2}
        svc._home = {"a": "w1", "b": "w2"}
        svc._cluster_links.add(frozenset({("w1", "g_a"), ("w2", "g_b")}))

        proxy_calls: list[dict] = []

        class _FakeBcast:
            async def proxy_subscribe(self, **kw):
                proxy_calls.append(kw)

        _give_adapter(svc, _FakeBcast())

        await svc.wire_creature("g_b", "b", "my_channel", "send")

        # ONE subscribe — and its direction is REVERSED: source listens
        # to target's sends.
        assert len(proxy_calls) == 1, proxy_calls
        sub = proxy_calls[0]
        assert sub["proxy_node"] == "w1"
        assert sub["peer_node"] == "w2"
        assert sub["graph_id"] == "g_b"
        assert sub["channel"] == "my_channel"


# ── cluster-graph view: cross-node connection = ONE graph in snapshot ─


class TestClusterGraphSnapshot:
    """The "Laboratory makes N terrariums look like 1" UX invariant.

    When two engine graphs on different workers have been linked by a
    cross-node channel wire, the cluster-wide
    ``runtime_graph_snapshot`` must return them as ONE graph (with a
    ``members`` list naming both halves), not two.  Single un-linked
    graphs surface unchanged so the host-only path still works.
    """

    def test_linked_engine_graphs_fold_into_one_cluster(self):
        svc = _make_service()
        svc._cluster_links.add(frozenset({("w1", "g_a"), ("w2", "g_b")}))
        engine_graphs = [
            {
                "node_id": "w1",
                "graph_id": "g_a",
                "creature_ids": ["alpha"],
                "channels": [{"name": "my_channel"}],
            },
            {
                "node_id": "w2",
                "graph_id": "g_b",
                "creature_ids": ["bravo"],
                "channels": [{"name": "my_channel"}],
            },
        ]
        out = svc._fold_clusters(engine_graphs)
        assert len(out) == 1, f"expected ONE cluster graph; got {out!r}"
        cluster = out[0]
        assert cluster["is_cluster"] is True
        # Union of creatures from both engine graphs.
        assert set(cluster["creature_ids"]) == {"alpha", "bravo"}
        # Dedup of channels by name — ``my_channel`` appears once.
        ch_names = [c["name"] for c in cluster["channels"]]
        assert ch_names == ["my_channel"]
        # Members carry the per-node graph_ids so the frontend can
        # issue ops to the right engine graph.
        members = {(m["node_id"], m["graph_id"]) for m in cluster["members"]}
        assert members == {("w1", "g_a"), ("w2", "g_b")}

    def test_transitive_links_form_one_cluster(self):
        # w1.g_a ↔ w2.g_b AND w2.g_b ↔ w3.g_c → all three in one cluster.
        svc = _make_service()
        svc._cluster_links.add(frozenset({("w1", "g_a"), ("w2", "g_b")}))
        svc._cluster_links.add(frozenset({("w2", "g_b"), ("w3", "g_c")}))
        engine_graphs = [
            {"node_id": "w1", "graph_id": "g_a", "creature_ids": ["a"], "channels": []},
            {"node_id": "w2", "graph_id": "g_b", "creature_ids": ["b"], "channels": []},
            {"node_id": "w3", "graph_id": "g_c", "creature_ids": ["c"], "channels": []},
        ]
        out = svc._fold_clusters(engine_graphs)
        assert len(out) == 1
        cluster = out[0]
        assert set(cluster["creature_ids"]) == {"a", "b", "c"}
        assert len(cluster["members"]) == 3

    async def test_wire_creature_rewrites_cluster_graph_id_to_creature_actual(self):
        # Frontend posts ``wire`` on the cluster's primary graph_id —
        # which is graph_a on worker-1.  Creature b lives on worker-2's
        # graph_b.  The service must rewrite ``graph_id`` to graph_b
        # before the worker call, else worker-2's engine raises
        # "graph not found".  The channel-replication call must also
        # use the rewritten graph_id so the channel lands on b's
        # actual graph.
        graph_a = GraphTopology(graph_id="g_a", creature_ids={"a"}, channels={})
        graph_b = GraphTopology(graph_id="g_b", creature_ids={"b"}, channels={})
        w1 = _FakeService(
            node_id="w1",
            graphs=[graph_a],
            creatures=[_info("a", name="alpha", graph_id="g_a")],
            channels_by_graph={"g_a": [ChannelInfo(name="ch2")]},
        )
        w2 = _FakeService(
            node_id="w2",
            graphs=[graph_b],
            creatures=[_info("b", name="bravo", graph_id="g_b")],
            channels_by_graph={"g_b": []},
        )
        wired = []

        async def _wire(*args, **kwargs):
            wired.append((args, kwargs))

        w2.wire_creature = _wire
        svc = _make_service()
        svc._remotes = {"w1": w1, "w2": w2}
        svc._home = {"a": "w1", "b": "w2"}
        _give_adapter(
            svc, SimpleNamespace(proxy_subscribe=AsyncMock(return_value=None))
        )

        # Frontend passes the cluster's primary graph_id ("g_a") —
        # creature b actually lives on g_b.
        await svc.wire_creature("g_a", "b", "ch2", "send")

        # The wire call MUST go to w2 with g_b (b's actual graph_id),
        # not g_a.
        assert wired == [(("g_b", "b", "ch2", "send"), {})]

    async def test_ensure_channel_replicated_records_cluster_link(self):
        # End-to-end at the unit tier: ``_ensure_channel_replicated``
        # populating ``_cluster_links`` is what makes the snapshot
        # fold the two graphs.
        graph_a = GraphTopology(graph_id="g_a", creature_ids={"a"}, channels={})
        graph_b = GraphTopology(graph_id="g_b", creature_ids={"b"}, channels={})
        w1 = _FakeService(
            node_id="w1",
            graphs=[graph_a],
            channels_by_graph={"g_a": [ChannelInfo(name="my_channel")]},
        )
        w2 = _FakeService(
            node_id="w2",
            graphs=[graph_b],
            channels_by_graph={"g_b": []},
        )
        w2.wire_creature = AsyncMock()
        svc = _make_service()
        svc._remotes = {"w1": w1, "w2": w2}
        svc._home = {"a": "w1", "b": "w2"}
        svc._cluster_links.add(frozenset({("w1", "g_a"), ("w2", "g_b")}))

        class _FakeBcast:
            async def proxy_subscribe(self, **kw):
                return None

        _give_adapter(svc, _FakeBcast())

        await svc.wire_creature("g_b", "b", "my_channel", "listen")

        assert frozenset({("w2", "g_b"), ("w1", "g_a")}) in svc._cluster_links, (
            "wire_creature cross-replication did not record a cluster link — "
            "the snapshot will render TWO separate graphs instead of one"
        )


# ── list_creatures resilience — the "offline cascade" bug ─────────────


class TestListCreaturesResilience:
    """When one worker's ``list_creatures`` fails or stalls, the fan-out
    must NOT (a) wipe the cluster name-cache of the failing worker's
    prior entries, nor (b) hold up returning the healthy workers'
    creatures.  Pre-fix the controller would log
    ``list_creatures failed on worker-1`` and the UI flipped every
    creature on worker-1 to "offline" because the resolver's cache
    lookup miss-fell-through to None.
    """

    async def test_fan_out_runs_in_parallel(self):
        started = set()
        all_started = asyncio.Event()
        release = asyncio.Event()

        class _GatedService(_FakeService):
            async def list_creatures(self):
                started.add(self.node_id)
                if len(started) == 3:
                    all_started.set()
                await release.wait()
                return tuple(self._creatures)

        svc = _make_service()
        svc._remotes = {
            node: _GatedService(
                node_id=node,
                creatures=[_info(cid, name=cid, graph_id=f"g_{node}")],
            )
            for node, cid in (("w1", "slow_cid"), ("w2", "fast_cid"), ("w3", "slow2"))
        }
        listing = asyncio.create_task(svc.list_creatures())
        try:
            await asyncio.wait_for(all_started.wait(), timeout=30)
            assert started == {"w1", "w2", "w3"}
            assert not listing.done()
            release.set()
            listed = await listing
            assert {c.creature_id for c in listed} == {"slow_cid", "fast_cid", "slow2"}
        finally:
            release.set()
            if not listing.done():
                listing.cancel()
            await asyncio.gather(listing, return_exceptions=True)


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
