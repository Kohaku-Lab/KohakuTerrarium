"""Unit tests for :mod:`kohakuterrarium.terrarium.wiring.wiring`."""

from kohakuterrarium.core.output_wiring import OutputWiringEntry
from kohakuterrarium.terrarium.wiring.wiring import (
    output_edge_id,
)

# ── output_edge_id / output_edge_to_dict ─────────────────────────


class TestOutputEdgeId:

    def test_distinct_for_different_entries(self):
        a = OutputWiringEntry(to="alice")
        b = OutputWiringEntry(to="bob")
        assert output_edge_id(a) != output_edge_id(b)
