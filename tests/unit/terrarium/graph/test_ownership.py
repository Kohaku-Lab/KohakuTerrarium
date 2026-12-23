"""Unit tests for :mod:`kohakuterrarium.terrarium.graph.ownership`."""

import pytest

from kohakuterrarium.terrarium.graph import ownership
from kohakuterrarium.terrarium.graph.topology import GraphTopology
from kohakuterrarium.utils.ordered_set import OrderedSet


@pytest.fixture
def graph():
    """low -> mid -> top <- side, listed with the youngest first."""
    return GraphTopology(
        graph_id="g",
        creature_ids=OrderedSet(["low", "mid", "top", "side", "alone"]),
        parent_links={"low": "mid", "mid": "top", "side": "top"},
        listen_edges={"low": {"a"}, "side": {"b"}},
        send_edges={"mid": {"a", "b"}},
    )


def test_the_line_below_lists_parents_before_their_children(graph):
    assert ownership.descendants(graph, "top") == ["mid", "side", "low"]
    assert ownership.descendants(graph, "low") == []
    assert ownership.children_of(graph, "top") == ["mid", "side"]


def test_the_line_above_starts_with_the_own_creator(graph):
    assert ownership.ancestors(graph, "low") == ["mid", "top"]
    assert ownership.ancestors(graph, "alone") == []


def test_a_loop_in_the_links_ends(graph):
    graph.parent_links["top"] = "low"
    assert set(ownership.descendants(graph, "top")) == {"mid", "side", "low"}
    assert ownership.ancestors(graph, "low") == ["mid", "top"]


def test_users_of_a_channel_listen_or_send(graph):
    assert ownership.channel_users(graph, "a") == {"low", "mid"}
    assert ownership.channel_users(graph, "b") == {"side", "mid"}
    assert ownership.channel_users(graph, "none") == set()
