"""What ktui says of creatures that go on in a session of their own."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from kohakuterrarium.terminal.ktui.asked.elsewhere import Next
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.remote.session import RemoteSession
from kohakuterrarium.terminal.ktui.splits import Moved, Splits, listed


def _shell(graphs, focus, channels=(), **engine):
    """A shell on creatures of ``graphs`` (name to graph id)."""
    said = []
    entries = {
        name: SimpleNamespace(
            creature=SimpleNamespace(creature_id=name, name=name, graph_id=graph),
            view=SimpleNamespace(tell=said.append),
        )
        for name, graph in graphs.items()
    }
    infos = {name: SimpleNamespace(direct=name in graphs) for name in channels}
    shell = SimpleNamespace(
        entries=entries,
        focus_id=focus,
        engine=SimpleNamespace(
            get_graph=lambda graph_id: SimpleNamespace(channels=infos), **engine
        ),
        leave_for=lambda there: said.append(there),
    )
    shell.focused = entries[focus]
    return shell, said


def test_a_split_is_told_once_with_its_channels():
    graphs = {"keeper": "g1", "ann": "g1", "scout": "g1", "stranger": "g9"}
    shell, said = _shell(graphs, "keeper", channels=("findings", "scout"))
    splits = Splits(shell)
    splits.follow()
    for name in ("ann", "scout"):
        shell.entries[name].creature.graph_id = "g2"
    splits.tell([])
    splits.tell([])
    assert said == [
        "ann, scout and #findings now live in a session of their own · @ann opens it"
    ]


def test_an_attached_session_says_where_they_went_and_leads_there():
    moved = {"scout": Moved("Scout", "g2", ["findings"])}
    shell, said = _shell({"keeper": "g1"}, "keeper", moved=moved)
    splits = Splits(shell)
    splits.tell(["scout", "writer"])
    assert said == [
        "Scout and #findings now live in a session of their own · @Scout opens it"
    ]
    splits.tell_again()
    assert len(said) == 2 and said[0] == said[1]
    assert not splits.open("writer", "")
    assert splits.open("scout", "look here")
    assert said.pop() == Next("g2", "scout", "look here")
    moved.clear()
    splits.tell_again()
    assert len(said) == 2


def test_a_long_list_ends_in_a_number():
    assert listed(["a"]) == "a"
    assert listed(["a", "b", "c", "d"]) == "a, b, c and d"
    assert listed(list("abcdef")) == "a, b, c, d and 2 more"


async def test_a_creature_gone_from_the_session_is_looked_up_in_the_server():
    def info(name):
        return {"creature_id": name, "name": name, "graph_id": "g1"}

    here = [info("keeper"), info("scout"), info("writer")]
    channels = [{"name": "design"}, {"name": "findings"}]
    elsewhere = {
        "session_id": "g2",
        "channels": [{"name": "findings"}, {"name": "scout", "direct": True}],
    }

    async def get(path, **_):
        if path.endswith("/creatures"):
            return here
        if path.endswith("/channels"):
            return channels
        if path.endswith("/active/scout"):
            return elsewhere
        raise RemoteError("no such session", 404)

    session = RemoteSession("http://box:9", "g1", token="")
    session.get = AsyncMock(side_effect=get)
    await session.refresh_creatures(announce=False)
    del here[1:], channels[1:]
    await session.refresh_creatures(announce=False)
    assert list(session.creatures) == ["keeper"]
    assert session.moved == {"scout": Moved("scout", "g2", ["findings"])}
    here.append(info("scout"))
    await session.refresh_creatures(announce=False)
    assert session.moved == {} and "scout" in session.creatures

    # A merge ended the session: ktui goes on in the one it is part of now.
    async def merged(path, **_):
        if path.endswith("/active/g1/creatures"):
            raise RemoteError("no such session", 404)
        if path.endswith("/active/g1"):
            return {"session_id": "g3"}
        return [{**one, "graph_id": "g3"} for one in here]

    session.get = AsyncMock(side_effect=merged)
    await session.refresh_creatures(announce=False)
    assert session.session_id == "g3"
    assert {c.graph_id for c in session.creatures.values()} == {"g3"}
    await session.close()
