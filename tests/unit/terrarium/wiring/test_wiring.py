"""Unit tests for :mod:`kohakuterrarium.terrarium.wiring.wiring`."""

from kohakuterrarium.core.output_wiring import OutputWiringEntry
from kohakuterrarium.terrarium.wiring.wiring import (
    output_edge_id,
)
import pytest
from kohakuterrarium.terrarium.wiring.wiring import (
    _coerce_output_entry,
    add_output_edge,
    add_secondary_sink,
    list_output_edges,
    remove_output_edge,
    remove_secondary_sink,
)


class _FakeConfig:
    def __init__(self):
        self.output_wiring: list[OutputWiringEntry] = []


class _FakeRouter:
    def __init__(self):
        self._secondary_outputs: list = []

    def add_secondary(self, sink):
        self._secondary_outputs.append(sink)

    def remove_secondary(self, sink):
        if sink in self._secondary_outputs:
            self._secondary_outputs.remove(sink)


class _FakeAgent:
    def __init__(self):
        self.config = _FakeConfig()
        self._wiring_resolver = None
        self._creature_id = None


class _FakeAgentWithRouter(_FakeAgent):
    def __init__(self):
        super().__init__()
        self.output_router = _FakeRouter()


class _FakeSink:
    pass


# ── output_edge_id / output_edge_to_dict ─────────────────────────


class TestOutputEdgeId:

    def test_deterministic(self):
        e = OutputWiringEntry(to="alice")
        assert output_edge_id(e) == output_edge_id(e)

    def test_distinct_for_different_entries(self):
        a = OutputWiringEntry(to="alice")
        b = OutputWiringEntry(to="bob")
        assert output_edge_id(a) != output_edge_id(b)


class TestOutputEdgeAPI:

    def test_add_string(self):
        a = _FakeAgent()
        eid = add_output_edge(a, "bob")
        assert len(a.config.output_wiring) == 1
        assert a.config.output_wiring[0].to == "bob"
        assert eid.startswith("wire_")

    def test_add_entry_object(self):
        a = _FakeAgent()
        e = OutputWiringEntry(to="bob", with_content=False)
        eid = add_output_edge(a, e)
        assert a.config.output_wiring[0] is e
        assert eid

    def test_remove_existing(self):
        a = _FakeAgent()
        eid = add_output_edge(a, "bob")
        ok = remove_output_edge(a, eid)
        assert ok is True
        assert a.config.output_wiring == []

    def test_remove_missing(self):
        a = _FakeAgent()
        ok = remove_output_edge(a, "wire_does_not_exist")
        assert ok is False

    def test_list(self):
        a = _FakeAgent()
        add_output_edge(a, "alice")
        add_output_edge(a, "bob")
        out = list_output_edges(a)
        assert len(out) == 2
        targets = [e["to"] for e in out]
        assert targets == ["alice", "bob"]

    def test_no_config_raises(self):
        a = _FakeAgent()
        a.config = None
        with pytest.raises(AttributeError, match="no config"):
            add_output_edge(a, "x")

    def test_config_without_output_wiring_attr(self):
        class _C:
            pass

        a = _FakeAgent()
        a.config = _C()
        # No output_wiring attribute → auto-created.
        add_output_edge(a, "x")
        assert getattr(a.config, "output_wiring", None) is not None


class TestSecondarySink:

    def test_remove_existing(self):
        a = _FakeAgentWithRouter()
        sink = _FakeSink()
        sid = add_secondary_sink(a, sink)
        ok = remove_secondary_sink(a, sid)
        assert ok is True
        assert sink not in a.output_router._secondary_outputs

    def test_remove_missing(self):
        a = _FakeAgentWithRouter()
        ok = remove_secondary_sink(a, "sink_deadbeef")
        assert ok is False


class TestCoerceOutputEntry:

    def test_string_to_entry(self):
        e = _coerce_output_entry("alice")
        assert isinstance(e, OutputWiringEntry)
        assert e.to == "alice"

    def test_dict_to_entry(self):
        e = _coerce_output_entry({"to": "bob", "with_content": False})
        assert e.to == "bob"
        assert e.with_content is False
