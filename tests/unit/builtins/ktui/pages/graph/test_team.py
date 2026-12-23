"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.pages.graph.team`."""

import pytest

from kohakuterrarium.builtins.ktui.pages.graph.team import Spot, Team, read
from kohakuterrarium.terrarium.graph.topology import ChannelInfo
from tests.unit.builtins.ktui.pages.graph.shell import entry, shell


def _team(names="abc", channels=("one", "two")):
    return Team(
        names={c: c.upper() for c in names}, channels=dict.fromkeys(channels, "")
    )


def test_it_reads_the_focused_graph_alone_and_leaves_direct_channels_out():
    here = shell(
        entry("lead", privileged=True),
        entry("coder"),
        entry("kid"),
        send_edges={"lead": {"tasks", "coder"}},
        listen_edges={"coder": {"tasks", "coder"}},
        parent_links={"kid": "coder"},
    )
    here.engine.graph.channels["coder"] = ChannelInfo("coder", direct=True)
    here.entries["elsewhere"] = entry("elsewhere", privileged=True)
    team = read(here)
    assert team.columns == ["lead", "coder", "kid"]
    assert list(team.channels) == ["review", "tasks"]
    assert team.sends["lead"] == team.listens["coder"] == {"tasks"}
    assert team.reach == {"lead": ("coder", "kid"), "coder": ("kid",)}
    assert team.rows[-2:] == ["direct:lead", "direct:coder"]


def test_nobody_to_message_is_no_row():
    assert read(shell(entry("solo", privileged=True))).reach == {}


@pytest.mark.parametrize(
    "spot, down, right, to",
    [
        (Spot(None, "a"), 1, 0, Spot("channel:one", "a")),
        (Spot("channel:one", "a"), -1, 0, Spot(None, "a")),
        (Spot("channel:one", "a"), 0, -1, Spot("channel:one", None)),
        (Spot("channel:two", "c"), 1, 0, Spot("channel:two", "c")),
        (Spot("channel:two", "c"), 0, 1, Spot("channel:two", "c")),
        # never onto the empty corner
        (Spot("channel:one", None), -1, 0, Spot("channel:one", None)),
        (Spot(None, "a"), 0, -1, Spot(None, "a")),
    ],
)
def test_a_step_stops_at_the_edges(spot, down, right, to):
    assert _team().step(spot, down, right) == to


def test_what_is_gone_gives_its_place_to_what_took_it():
    before = _team("abc", ("one", "three", "two"))
    here = Spot("channel:three", "b")
    assert _team("xab", ("one", "three", "zero")).has(here), "moved, not gone"
    assert _team("ac", ("one", "two")).nearest(here, before) == Spot("channel:two", "c")
    assert _team("a", ("one",)).nearest(here, before) == Spot("channel:one", "a")
    assert _team("ac", ()).nearest(here, before) == Spot(None, "c")
    # on a channel's name when the last channel goes: the first creature
    assert _team("ac", ()).nearest(Spot("channel:three"), before) == Spot(None, "a")
