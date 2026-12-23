"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.pages.graph.edits`: what is changed, and
what undo makes of it, read back from the graph."""

import pytest

from kohakuterrarium.builtins.ktui.pages.graph.edits import GraphEdit
from tests.unit.builtins.ktui.pages.graph.shell import entry, shell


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
    assert not edits.changes, "the same key starts it again; undo is for the wiring"


async def test_the_last_creature_stays(edits):
    del edits.shell.entries["b"]
    await edits._run(edits.remove_creature("a"))
    assert edits.shell.said == ["the last creature stays (/exit leaves)"]
