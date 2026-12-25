"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.pages.graph.edits`: what is changed, and
what undo makes of it, read back from the graph."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from kohakuterrarium.terminal.ktui.remote.absence import Absence
from kohakuterrarium.terminal.ktui.pages.graph.edits import GraphEdit
from kohakuterrarium.terminal.ktui.pages.graph.team import read
from kohakuterrarium import Terrarium
from kohakuterrarium.core.config.types import AgentConfig, SpawnConfig
from tests.unit.terminal.ktui.pages.graph.shell import entry, shell


@pytest.fixture
def edits():
    return GraphEdit(shell(entry("a"), entry("b"), send_edges={"a": {"review"}}))


async def test_undo_goes_back_through_the_changes_the_newest_first(edits):
    graph, said = edits.shell.engine.graph, edits.shell.said
    await edits._run(edits.toggle("a", "review", "send"))
    await edits._run(edits.toggle("b", "tasks", "listen"))
    assert graph.send_edges["a"] == set() and graph.listen_edges["b"] == {"tasks"}
    assert said == ["a no longer sends to #review", "b now listens to #tasks"]
    await edits._run(edits.undo())
    assert graph.listen_edges["b"] == set() and graph.send_edges["a"] == set()
    await edits._run(edits.undo())
    assert graph.send_edges["a"] == {"review"}
    await edits._run(edits.undo())
    assert not edits.changes and len(said) == 4, "nothing left, nothing said"


async def test_the_same_change_twice_is_none(edits):
    for _ in range(2):
        await edits._run(edits.toggle("a", "tasks", "send"))
    assert edits.shell.engine.graph.send_edges["a"] == {"review"}


async def test_a_new_channel_is_taken_back_only_while_it_is_empty(edits):
    engine, said = edits.shell.engine, edits.shell.said
    await edits._run(edits.add_channel("ops"))
    engine.history["ops"] = ["hello"]
    await edits._run(edits.undo())
    assert "ops" in engine.graph.channels and "has messages" in said[-1]
    await edits._run(edits.add_channel("empty"))
    await edits._run(edits.undo())
    assert "empty" not in engine.graph.channels


async def test_a_new_channel_is_made_without_who_is_away():
    away = entry("b")
    away.creature.absence = Absence("shed", 0.0, "")
    edits = GraphEdit(shell(entry("a"), away))
    await edits._run(edits.add_channel("ops"))
    graph = edits.shell.engine.graph
    assert "ops" in graph.send_edges["a"] and "ops" in graph.listen_edges["a"]
    assert "ops" not in graph.send_edges.get("b", ()) and "b" in edits.shell.said[-1]


async def test_a_change_that_fails_is_said_and_not_undone_later(edits):
    del edits.shell.engine.graph.channels["tasks"]
    await edits._run(edits.toggle("a", "tasks", "send"))
    assert edits.shell.said[-1].startswith("not changed:") and not edits.changes


async def test_undo_stays_in_the_graph_of_the_change(edits, monkeypatch):
    """The conversation may be in another graph by then, with a channel of the same name."""
    engine = edits.shell.engine
    await edits._run(edits.toggle("b", "tasks", "send"))
    await edits._run(edits.add_channel("ops"))
    asked = []

    async def note(graph_id, *args, **kwargs):
        asked.append(graph_id)

    monkeypatch.setattr(engine, "remove_channel", note)
    monkeypatch.setattr(engine, "wire_creature", note)
    monkeypatch.setattr(engine.graph, "graph_id", "another")
    await edits._run(edits.undo())
    await edits._run(edits.undo())
    assert asked == ["g", "g"]


async def test_undo_brings_back_who_left_the_session_with_its_line():
    """The creature on screen keeps the graph's id, the channel stays with the other."""
    async with Terrarium() as engine:
        ben, ann = [
            await engine.add_creature(AgentConfig(name=name), io="headless")
            for name in ("ben", "ann")
        ]
        await engine.connect(ann, ben, channel="talk")
        here = shell(entry("ben"), entry("ann"))
        here.engine = engine
        known = {"ben": ben, "ann": ann}
        here.entries = {
            one.creature_id: SimpleNamespace(
                creature=one, view=SimpleNamespace(name=name)
            )
            for name, one in known.items()
        }
        here.focus_id = ben.creature_id
        edits = GraphEdit(here)
        await edits._run(edits.toggle(ben.creature_id, "talk", "listen"))
        assert ben.graph_id != ann.graph_id and ann.send_channels == ["talk"]
        await edits._run(edits.undo())
        assert ben.graph_id == ann.graph_id and ben.listen_channels == ["talk"]


async def test_a_change_of_a_creature_that_left_is_not_reversed(edits):
    await edits._run(edits.toggle("b", "tasks", "send"))
    del edits.shell.entries["b"]
    await edits._run(edits.undo())
    assert edits.shell.said[-1] == "that creature is gone" and not edits.changes


async def test_stopping_asks_only_while_the_creature_works(edits):
    shell, answers, asked, calls = edits.shell, [False, True], [], []

    async def panel(spec):
        asked.append(spec.question)
        return answers.pop(0)

    async def stop(cid):
        calls.append(("stop", cid))

    async def start(cid):
        calls.append(("start", cid))

    shell.panel, shell.engine.stop, shell.engine.start = panel, stop, start
    await edits._run(edits.stop_creature("b"))
    await edits._run(edits.start_creature("b"))
    assert calls == [("stop", "b"), ("start", "b")] and not asked
    shell.entries["a"].agent.busy = True
    await edits._run(edits.stop_creature("a"))
    assert len(calls) == 2 and asked == ["a is working. Stop it and what it runs?"]
    await edits._run(edits.stop_creature("a"))
    assert calls[2:] == [("stop", "a")]
    away = [{"name": "b", "machine": "w1"}]
    edits.shell.engine.stop = AsyncMock(return_value=away)
    await edits._run(edits.stop_creature("b"))
    later = "Still to be stopped: b on 'w1', as soon as that machine is back."
    assert edits.shell.said[-1] == later
    assert not edits.changes, "the same key starts it again; undo is for the wiring"


async def test_one_whose_machine_is_away_is_changed_for_when_it_is_back(edits):
    here, asked = edits.shell, []
    far = entry("far", busy=True, absence=Absence("w1", 0, "stop"))
    here.entries["far"] = far

    async def panel(spec):
        asked.append(spec.question)
        return True

    later = [{"name": "far", "machine": "w1"}]
    here.panel, here.engine.start = panel, AsyncMock()
    here.engine.stop = here.engine.remove_creature = AsyncMock(return_value=later)
    await edits._run(edits.stop_creature("far"))
    assert not asked, "what it works on is not known"
    await edits._run(edits.start_creature("far"))
    await edits._run(edits.remove_creature("far", read(here)))
    when = "far on 'w1', as soon as that machine is back."
    assert len(asked) == 1 and here.said == [
        f"Still to be stopped: {when}",
        "far will not be stopped",
        f"removed far. Still to be removed: {when}",
    ]
    await edits._run(edits.toggle("far", "tasks", "send"))
    assert here.said[-1] == "far can be changed once w1 is back"
    assert "far" not in here.engine.graph.send_edges and not edits.changes


async def test_the_last_creature_stays(edits):
    del edits.shell.entries["b"]
    await edits._run(edits.remove_creature("a", read(edits.shell)))
    assert edits.shell.said == ["the last creature stays (/exit leaves)"]


def _family(*others):
    """``lead`` created ``coder``, which created ``kid``."""
    names = ["lead", "coder", "kid", *others]
    links = {"coder": "lead", "kid": "coder"}
    edits = GraphEdit(shell(*map(entry, names), parent_links=links))
    here, removed, asked = edits.shell, [], []

    async def remove(cid, *, subtree=False):
        removed.append((cid, subtree))
        return [{"name": "kid", "machine": "w1"}] if subtree else []

    async def panel(spec):
        asked.append(spec)
        return here.answer

    here.engine.remove_creature, here.panel = remove, panel
    return edits, removed, asked


@pytest.mark.parametrize(
    "answer, removed_as, said",
    [
        ("only", [("coder", False)], ["removed coder"]),
        (
            "subtree",
            [("coder", True)],
            [
                "removed coder and 1 below it. Still to be removed: kid on 'w1', as "
                "soon as that machine is back."
            ],
        ),
        ("not", [], []),
        (None, [], []),
    ],
)
async def test_removing_one_that_created_others_asks_what_becomes_of_them(
    answer, removed_as, said
):
    edits, removed, asked = _family()
    edits.shell.answer = answer
    await edits._run(edits.remove_creature("coder", read(edits.shell)))
    (spec,) = asked
    assert [i["value"] for i in spec.items] == ["not", "only", "subtree"]
    assert "lead takes it over" in spec.items[1]["label"]
    assert spec.items[2]["detail"] == "kid"
    assert (removed, edits.shell.said) == (removed_as, said)


async def test_everything_may_go_only_when_someone_stays():
    for others, offered in ((), ["not", "only"]), (("b",), ["not", "only", "subtree"]):
        edits, _, asked = _family(*others)
        edits.shell.answer = None
        await edits._run(edits.remove_creature("lead", read(edits.shell)))
        assert [i["value"] for i in asked[0].items] == offered
        assert "takes it over" not in asked[0].items[1]["label"], "nobody is above it"


async def test_one_without_children_is_removed_after_a_plain_question():
    edits, removed, asked = _family()
    edits.shell.answer = True
    await edits._run(edits.remove_creature("kid", read(edits.shell)))
    assert removed == [("kid", False)] and hasattr(asked[0], "question")


def _filled(edits, **values):
    """The form is saved with ``values`` in place of what it shows."""
    shown = []

    async def ask(title, fields, save=None):
        shown.extend(fields)
        return {f["name"]: f["value"] for f in fields} | values

    edits.shell.forms = SimpleNamespace(ask=ask)
    return shown


async def test_a_channel_is_changed_and_changed_back(edits):
    channels = edits.shell.engine.graph.channels
    _filled(edits)
    await edits._run(edits.edit_channel("review"))
    assert not edits.changes and not edits.shell.said, "nothing was changed"
    _filled(edits, description=" what is ready ", closed="closed")
    await edits._run(edits.edit_channel("review"))
    review = channels["review"]
    assert (review.description, review.closed) == ("what is ready", True)
    await edits._run(edits.undo())
    assert (channels["review"].description, channels["review"].closed) == ("", False)


async def test_who_reads_at_once_is_changed_for_a_channel_and_for_one_creature(edits):
    channels = edits.shell.engine.graph.channels
    _filled(edits, mode="addressed", messages="4")
    await edits._run(edits.edit_channel("review"))
    _filled(edits, mode="named")
    await edits._run(edits.edit_listener("a", "review"))
    apart = {"members": {"a": {"mode": "named"}}}
    whole = {"mode": "addressed", "messages": 4}
    assert channels["review"].attention == {**whole, **apart}
    await edits._run(edits.undo())
    assert channels["review"].attention == whole
    # An emptied field goes back to what holds for all.
    _filled(edits, mode="", messages="")
    await edits._run(edits.edit_channel("review"))
    assert channels["review"].attention is None
    _filled(edits, messages="many")
    await edits._run(edits.edit_channel("review"))
    assert channels["review"].attention is None and "messages" in edits.shell.said[-1]


async def test_only_the_limits_that_changed_are_sent():
    edits, _, _ = _family()
    edits.shell.entries["lead"].creature.is_privileged = True
    sent = []

    async def budget(cid, **limits):
        sent.append((cid, limits))

    edits.shell.engine.set_spawn_budget = budget
    shown = _filled(edits, first="unlimited")
    await edits._run(edits.limit_creature("lead", read(edits.shell)))
    assert [f["name"] for f in shown] == ["first", "ratio"], "it has no limit itself"
    _filled(edits, ratio="0.25")
    await edits._run(edits.limit_creature("lead", read(edits.shell)))
    edits.shell.entries["coder"].creature.spawn = SpawnConfig(limit=3)
    shown = _filled(edits, limit="6")
    await edits._run(edits.limit_creature("coder", read(edits.shell)))
    assert [f["name"] for f in shown] == ["limit"]
    assert "6" in shown[0]["options"], "twice as many is offered"
    _filled(edits)
    await edits._run(edits.limit_creature("coder", read(edits.shell)))
    assert sent == [
        ("lead", {"first": "unlimited"}),
        ("lead", {"ratio": 0.25}),
        ("coder", {"limit": 6}),
    ]
