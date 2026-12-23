"""Unit tests for :mod:`kohakuterrarium.terrarium.graph.team`."""

from types import SimpleNamespace

from kohakuterrarium.core.environment import Environment
from kohakuterrarium.core.memory.model import USER, NoteChange
from kohakuterrarium.terrarium.graph.team import connect_team


class _Engine:
    def __init__(self):
        self._creatures = {}

    def add(self, name, environment, graph_id="g", *, reads=True):
        board = environment.team_notes
        view = SimpleNamespace(board=board, noticed=lambda change: None)
        view = view if reads else None
        agent = SimpleNamespace(environment=environment, team_notes=view)
        self._creatures[name] = SimpleNamespace(agent=agent, graph_id=graph_id)
        return agent


class _Link:
    def __init__(self, *graphs):
        self.graphs, self.changes = graphs, []

    def linked(self, graph_id):
        return graph_id in self.graphs

    def changed(self, graph_id):
        self.changes.append(graph_id)


def _write(board):
    board.put(NoteChange(name="a", text="x", by=USER, where="team", id="team:1:a"))


def test_the_members_are_the_creatures_of_the_graph():
    engine, here = _Engine(), Environment()
    ada = engine.add("ada", here)
    engine.add("eve", Environment(), "other")
    connect_team(here, engine)
    host = here.team_notes.host
    assert host.agents() == [ada] and not here.team_notes.shared()
    bob = engine.add("bob", here)
    assert host.agents() == [ada, bob] and here.team_notes.shared()
    connect_team(here, _Engine())
    assert here.team_notes.host is host, "connected once"


def test_one_that_reads_no_team_notes_makes_no_team():
    engine, here = _Engine(), Environment()
    guest = engine.add("guest", here, reads=False)
    engine.add("ada", here)
    connect_team(here, engine)
    assert guest not in here.team_notes.host.agents()
    assert not here.team_notes.shared()
    engine._team_link = _Link("g")
    assert here.team_notes.shared(), "the graph is known by any member"


def test_only_a_graph_on_several_machines_tells_of_a_change():
    engine, here = _Engine(), Environment()
    engine.add("ada", here)
    connect_team(here, engine)
    _write(here.team_notes)
    engine._team_link = link = _Link("other")
    _write(here.team_notes)
    assert link.changes == [] and not here.team_notes.shared()
    engine._team_link = link = _Link("g")
    _write(here.team_notes)
    assert link.changes == ["g"] and here.team_notes.shared()


def test_a_graph_outlives_neither_its_engine_nor_its_creatures():
    here = Environment()
    connect_team(here, _Engine())
    assert here.team_notes.host.agents() == [] and not here.team_notes.shared()
    _write(here.team_notes)
