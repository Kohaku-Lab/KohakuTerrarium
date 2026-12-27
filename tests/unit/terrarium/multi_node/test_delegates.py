"""Whom a wire of a creature means, and a creature that is on no machine."""

import pytest

from kohakuterrarium.terrarium.graph.identity import AmbiguousTargetError
from kohakuterrarium.terrarium.service.remote import CreatureNotHostedHere

from tests.unit.terrarium.multi_node.test_service import (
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


# ── _route_per_creature retry paths (896-904) ────────────────


class TestRoutePerCreatureRetry:

    async def test_a_creature_that_no_machine_has_is_not_found(self):
        svc = _make_service(remote_specs={"w1": [_info("c1")]})

        async def gone(cid, **_):
            raise CreatureNotHostedHere("nope")

        svc._remotes["w1"].creature_status = svc._remotes["w1"].interrupt = gone
        assert await svc.creature_status("c1") is None
        with pytest.raises(KeyError):
            await svc.interrupt("c1")
