"""Cross-node connect / disconnect coverage for
:mod:`kohakuterrarium.terrarium.multi_node.service`.

These tests put alice on worker-1 and bob on worker-2, give the engine of this
computer a fake ``_broadcast_adapter``, and drive the cross-node branches.
"""

import asyncio

import pytest

from kohakuterrarium.terrarium.graph.identity import GraphNameConflictError

from tests.unit.terrarium.multi_node.test_service import (
    _info,
    _make_service,
)


class TestCrossNodeConnect:
    async def test_concurrent_connects_cannot_merge_duplicate_names_transitively(self):
        svc = _make_service(
            remote_specs={
                "w1": [_info("alice", name="duplicate", graph_id="g-w1")],
                "w2": [_info("bridge", name="bridge", graph_id="g-w2")],
                "w3": [_info("carol", name="duplicate", graph_id="g-w3")],
            }
        )
        svc._home.update({"alice": "w1", "bridge": "w2", "carol": "w3"})

        async def noop_wire(*args, **kwargs):
            return None

        for remote in svc._remotes.values():
            remote.wire_creature = noop_wire

        results = await asyncio.gather(
            svc.connect("alice", "bridge", channel="left"),
            svc.connect("bridge", "carol", channel="right"),
            return_exceptions=True,
        )

        assert sum(isinstance(item, GraphNameConflictError) for item in results) == 1
        assert len(svc._cluster_links) == 1

    @pytest.mark.parametrize(
        ("beside", "links"),
        [
            ({"w1": "g-w1", "w2": "g-w2"}, []),
            ({"w3": "g-w3", "w4": "g-w4"}, [("w1", "w3"), ("w2", "w4")]),
        ],
        ids=["in the graphs of the two", "in graphs linked with them"],
    )
    async def test_two_members_of_one_name_keep_teams_apart(self, beside, links):
        specs = {
            "w1": [_info("alice", name="alice", graph_id="g-w1")],
            "w2": [_info("bob", name="bob", graph_id="g-w2")],
        }
        for node, graph_id in beside.items():
            one = _info(f"worker-{node}", name="worker", graph_id=graph_id)
            specs.setdefault(node, []).append(one)
        svc = _make_service(remote_specs=specs)
        svc._home.update({"alice": "w1", "bob": "w2"})
        before = {frozenset((node, f"g-{node}") for node in link) for link in links}
        svc._cluster_links.update(before)
        with pytest.raises(GraphNameConflictError, match="worker"):
            await svc.connect("alice", "bob", channel="chat")
        assert svc._cluster_links == before
