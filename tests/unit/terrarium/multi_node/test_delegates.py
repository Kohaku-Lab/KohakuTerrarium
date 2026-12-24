"""Cover the per-creature delegate routing in
:mod:`kohakuterrarium.terrarium.multi_node.service`.

Every delegate just calls ``_route_per_creature``; we drive each one
through a fake service and assert the underlying method was invoked
with the expected arguments.
"""

import pytest

from kohakuterrarium.terrarium.graph.identity import AmbiguousTargetError

from tests.unit.terrarium.multi_node.test_service import (
    _FakeService,
    _info,
    _make_service,
)


def _cluster_service(extra=()):
    """Graph g1 on w1 linked with g2 on w2; g3 on w2 stands alone."""
    svc = _make_service(
        remote_specs={
            "w1": [
                _info("c1", "caller", "g1"),
                _info("c2", "mate", "g1"),
                _info("c5", "shared", "g1"),
            ],
            "w2": [
                _info("c3", "peer", "g2"),
                _info("c7", "shared", "g2"),
                _info("c4", "stranger", "g3"),
                *extra,
            ],
        }
    )
    svc._cluster_links.add(frozenset({("w1", "g1"), ("w2", "g2")}))
    return svc


# ── Per-creature delegates — exercise each routing pass-through ──


# ── Output wiring routing ───────────────────────────────────


class TestOutputWiringRouting:

    @pytest.mark.parametrize(
        "target,sent,cluster_target",
        [
            ("root", "root", False),
            ("mate", "mate", False),
            ("nobody", "nobody", False),
            # Known to the cluster, but not a member of this one.
            ("stranger", "stranger", False),
            ("peer", "c3", True),
            ("c3", "c3", True),
            # The caller's own graph wins over a peer with the same name.
            ("shared", "shared", False),
        ],
    )
    async def test_wire_output_resolves_targets_in_the_cluster(
        self, target, sent, cluster_target
    ):
        svc = _cluster_service()
        calls = []

        async def _wire(cid, entry, *, cluster_target=False):
            calls.append((cid, entry, cluster_target))
            return {"edge_id": "new"}

        svc._remotes["w1"].wire_output = _wire
        out = await svc.wire_output("c1", {"to": target, "with_content": False})
        assert out == {"edge_id": "new"}
        assert calls == [("c1", {"to": sent, "with_content": False}, cluster_target)]

    async def test_wire_output_refuses_a_name_two_peers_share(self):
        svc = _cluster_service(extra=[_info("c6", "peer", "g2")])
        with pytest.raises(AmbiguousTargetError):
            await svc.wire_output("c1", "peer")


class TestWireCreatureRouting:

    async def test_normal_creature(self):
        svc = _make_service(remote_specs={"w1": [_info("c1")]})
        forwarded = []

        async def _wire(*args, **kwargs):
            forwarded.append((args, kwargs))

        svc._remotes["w1"].wire_creature = _wire
        await svc.wire_creature("g1", "c1", "chat", "listen")
        assert forwarded == [(("g", "c1", "chat", "listen"), {"enabled": True})]


# ── _route_per_creature retry paths (896-904) ────────────────


class TestRoutePerCreatureRetry:

    async def test_retry_to_different_node_succeeds(self):
        from kohakuterrarium.terrarium.service.remote import (
            CreatureNotHostedHere,
        )

        # ``_home`` is stale — it points at w1, but c1 actually moved to
        # w2.  The first routed call hits w1, gets ``CreatureNotHostedHere``,
        # re-resolves via a ``list_creatures`` fan-out (which finds c1 on
        # w2), and retries there.
        svc = _make_service(remote_specs={"w1": [], "w2": [_info("c1")]})
        svc._home["c1"] = "w1"

        async def _boom(cid):
            raise CreatureNotHostedHere("nope")

        svc._remotes["w1"].creature_status = _boom
        out = await svc.creature_status("c1")
        # Retry path returns the worker (w2) that genuinely hosts it.
        assert out == {"running": True}

    async def test_retry_to_same_node_raises_key_error(self):
        from kohakuterrarium.terrarium.service.remote import (
            CreatureNotHostedHere,
        )

        svc = _make_service(remote_specs={"w1": [_info("c1")]})

        async def _always_boom(cid):
            raise CreatureNotHostedHere("nope")

        svc._remotes["w1"].creature_status = _always_boom
        # Re-resolve finds the same (only) node → retry stalls → KeyError,
        # which ``creature_status`` swallows to ``None``.
        out = await svc.creature_status("c1")
        assert out is None

    async def test_retry_eventually_raises_when_no_other_home(self):
        from kohakuterrarium.terrarium.service.remote import (
            CreatureNotHostedHere,
        )

        svc = _make_service(remote_specs={"w1": [_info("c1")]})

        async def _boom(cid, **_):
            raise CreatureNotHostedHere("nope")

        svc._remotes["w1"].creature_status = _boom
        # interrupt re-raises KeyError instead of swallowing.
        svc._remotes["w1"].interrupt = _boom
        with pytest.raises(KeyError):
            await svc.interrupt("c1")


# ── Subscribe stream failure paths (842-843, 850-851, 857-858) ──


class TestSubscribeStreamErrors:
    async def test_pump_swallows_exception(self):
        svc = _make_service(remote_specs={"w1": []})

        async def _boom(filter=None):
            raise RuntimeError("subscribe failed")
            yield  # pragma: no cover

        svc._remotes["w1"].subscribe = _boom

        # Stream completes naturally even though the worker pump raised.
        events = []
        try:
            async for ev in svc.subscribe():
                events.append(ev)
                if len(events) >= 1:
                    break
        except RuntimeError:
            pytest.fail("Stream should swallow internal pump exceptions")
        assert events == []


# ── runtime_graph_snapshot remote error path ──────────────────


class TestRuntimeGraphRemoteFailure:
    async def test_remote_snapshot_failure_swallowed(self):
        # One worker's snapshot raises; the other's still lands.
        svc = _make_service(remote_specs={"w1": []})

        async def _good_snap():
            return {"version": 1, "graphs": []}

        async def _remote_boom():
            raise RuntimeError("snap failed")

        svc._remotes["w1"].runtime_graph_snapshot = _good_snap
        bad = _FakeService(node_id="w2")
        bad.runtime_graph_snapshot = _remote_boom
        svc._remotes["w2"] = bad
        out = await svc.runtime_graph_snapshot()
        # No crash; the healthy worker's snapshot still present.
        assert "graphs" in out
