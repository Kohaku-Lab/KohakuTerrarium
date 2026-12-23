"""Unit tests for :mod:`kohakuterrarium.builtins.plugins.permgate.inherit`."""

from itertools import product

import pytest

from kohakuterrarium.builtins.plugins.permgate.inherit import child_options
from kohakuterrarium.builtins.plugins.permgate.plugin import PermGatePlugin

TOOLS = ("bash", "write", "read", "glob")
GATED = ([], ["*"], ["bash"], ["bash", "write"], ["*", "read"])
ALLOWED = ([], ["bash"], ["write", "read"], ["bash", "write"])
CONFIGS = [
    {"gated_tools": gated, "allowlist": allowed}
    for gated, allowed in product(GATED, ALLOWED)
]


def _asks(options):
    gate = PermGatePlugin(**options)
    return {tool for tool in (*TOOLS, "other") if gate._gates_tool(tool)}


@pytest.mark.parametrize("parent", CONFIGS)
def test_a_child_asks_wherever_either_of_the_two_asks(parent):
    for own in CONFIGS:
        assert _asks(child_options(parent, own)) == _asks(parent) | _asks(own), own


@pytest.mark.parametrize("parent", CONFIGS)
def test_a_child_without_a_gate_asks_as_its_parent_does(parent):
    options = PermGatePlugin(**parent, timeout_s=5, surface="chat").options
    got = child_options(options, None)
    assert got == options
    got["allowlist"].append("rm")
    assert "rm" not in options["allowlist"]


@pytest.mark.parametrize(
    ("ours", "theirs", "expected"),
    [(None, None, None), (60, None, 60), (None, 30, 30), (60, 30, 30), (30, 60, 30)],
)
def test_the_shorter_wait_counts(ours, theirs, expected):
    assert child_options({"timeout_s": ours}, {"timeout_s": theirs})["timeout_s"] == (
        expected
    )


def test_the_child_may_choose_where_it_asks():
    assert child_options({"surface": "modal"}, {"surface": "chat"})["surface"] == "chat"
    assert child_options({"surface": "chat"}, {})["surface"] == "chat"


@pytest.mark.parametrize("called", ["search_history", "search_memory"])
@pytest.mark.parametrize("written", ["search_history", "search_memory"])
def test_a_renamed_tool_is_gated_under_either_name(called, written):
    assert PermGatePlugin(gated_tools=[written])._gates_tool(called)
    assert not PermGatePlugin(allowlist=[written])._gates_tool(called)
    # Allowed by the parent under one name, by the child under the other.
    options = child_options({"allowlist": [written]}, {"allowlist": [called]})
    assert not PermGatePlugin(**options)._gates_tool(called)
    options = child_options({"gated_tools": [written]}, {"gated_tools": ["read"]})
    assert PermGatePlugin(**options)._gates_tool(called)
