"""Unit tests for which saved to-do list belongs to the live branch."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugins.todo import board
from kohakuterrarium.builtins.plugins.todo.board import STATE_KEY, ListHistory
from kohakuterrarium.modules.plugin.base import PluginContext


def _items(*names):
    return [{"content": name, "status": "pending"} for name in names]


def _store(session_id="s1"):
    return SimpleNamespace(state={}, session_id=session_id)


def _agent(store=None, *branches):
    """An agent whose live path is ``branches`` (branch of turn 1, 2, ...)."""
    agent = SimpleNamespace(session_store=store)
    _move(agent, *branches)
    return agent


def _move(agent, *branches):
    path = list(enumerate(branches, start=1))
    agent._turn_index, agent._branch_id = path[-1] if path else (0, 0)
    agent._parent_branch_path = path[:-1]


def _context(agent, name="worker"):
    return PluginContext(agent_name=name, _host_agent=agent, _plugin_name="todo")


def _bound(agent, name="worker"):
    history = ListHistory()
    history.bind(_context(agent, name))
    return history


def _names(history):
    return [item["content"] for item in history.current()]


@pytest.mark.parametrize("store", [None, _store()])
def test_the_list_follows_the_live_branch(store):
    agent = _agent(store, 1)
    history = _bound(agent)
    assert history.current() == []
    history.replace(_items("turn 1"))
    _move(agent, 1, 1)
    assert _names(history) == ["turn 1"]
    history.replace(_items("turn 2"))
    history.replace(_items("turn 2, later"))
    assert _names(history) == ["turn 2, later"]

    _move(agent, 1, 2)
    assert _names(history) == ["turn 1"], "a regenerated turn starts from turn 1"
    history.replace(_items("turn 2, branch 2"))
    _move(agent, 1, 2, 1)
    assert _names(history) == ["turn 2, branch 2"]

    _move(agent, 2)
    assert history.current() == [], "turn 1 was edited before any list existed"
    _move(agent, 1, 1, 1)
    assert _names(history) == ["turn 2, later"], "the first branch kept its list"


def test_a_list_set_before_any_user_turn_is_on_every_branch():
    agent = _agent(_store())
    history = _bound(agent)
    history.replace(_items("startup"))
    _move(agent, 3)
    assert _names(history) == ["startup"]


def test_a_new_plugin_instance_reads_the_saved_lists():
    store = _store()
    _bound(_agent(store, 1)).replace(_items("kept"))
    assert _names(_bound(_agent(store, 1, 1))) == ["kept"]


def test_creatures_sharing_a_session_keep_separate_lists():
    store = _store()
    one, two = _bound(_agent(store, 1), "one"), _bound(_agent(store, 1), "two")
    one.replace(_items("mine"))
    assert two.current() == []
    two.replace(_items("theirs"))
    assert _names(one) == ["mine"]


def test_a_fork_forgets_lists_from_after_the_fork_point():
    parent = _store("parent")
    agent = _agent(parent, 1)
    history = _bound(agent)
    history.replace(_items("turn 1"))
    _move(agent, 1, 1, 1)
    history.replace(_items("turn 3 of the parent"))

    child = SimpleNamespace(state=dict(parent.state), session_id="child")
    forked = _agent(child, 1)
    resumed = _bound(forked)
    assert _names(resumed) == ["turn 1"]
    _move(forked, 1, 1, 1)
    assert _names(resumed) == ["turn 1"], "the child's own turn 3 set no list"
    assert _names(history) == ["turn 3 of the parent"]


def test_reopening_the_same_session_keeps_other_branches():
    store = _store()
    agent = _agent(store, 1)
    _bound(agent).replace(_items("branch 1"))
    _move(agent, 2)
    again = _bound(agent)
    assert again.current() == []
    _move(agent, 1)
    assert _names(again) == ["branch 1"]


def test_a_store_attached_later_is_used():
    agent = _agent(None, 1)
    history = _bound(agent)
    history.replace(_items("in memory"))
    agent.session_store = _store()
    assert _names(history) == ["in memory"]
    history.replace(_items("saved"))
    assert _names(_bound(agent)) == ["saved"]


def test_old_off_path_revisions_are_dropped_past_the_bound(monkeypatch):
    monkeypatch.setattr(board, "MAX_REVISIONS", 3)
    agent = _agent(_store(), 1)
    history = _bound(agent)
    history.replace(_items("branch 1"))
    for branch in range(2, 7):
        _move(agent, branch)
        history.replace(_items(f"branch {branch}"))
    assert len(history._revisions()) == 3
    _move(agent, 4)
    assert _names(history) == ["branch 4"]
    _move(agent, 1)
    assert history.current() == [], "the oldest off-path revision was trimmed"


def test_pruning_keeps_every_revision_on_the_live_path(monkeypatch):
    monkeypatch.setattr(board, "MAX_REVISIONS", 3)
    agent = _agent(_store(), 1)
    history = _bound(agent)
    for turn in range(1, 6):
        _move(agent, *[1] * turn)
        history.replace(_items(f"turn {turn}"))
    assert len(history._revisions()) == 5
    _move(agent, 1, 1, 2)
    assert _names(history) == ["turn 2"]


def test_regenerating_an_early_turn_works_after_more_than_fifty_revisions():
    agent = _agent(_store(), 1)
    history = _bound(agent)
    for turn in range(1, 61):
        _move(agent, *[1] * turn)
        history.replace(_items(f"turn {turn}"))
    assert len(history._revisions()) == 60
    assert _names(history) == ["turn 60"]
    _move(agent, *[1] * 4, 2)
    assert _names(history) == ["turn 4"]
    history.replace(_items("turn 5, branch 2"))
    assert _names(history) == ["turn 5, branch 2"]


def test_a_store_swap_does_not_carry_the_previous_list_over():
    first = _store("first")
    agent = _agent(first, 1)
    history = _bound(agent)
    history.replace(_items("old"))
    second = _store("second")
    agent.session_store = second
    assert history.current() == []
    history.replace(_items("new"))
    assert _names(history) == ["new"]
    assert _names(_bound(agent)) == ["new"]
    agent.session_store = first
    assert _names(history) == ["old"]


@pytest.mark.parametrize(
    "saved",
    [
        "text",
        {},
        {"lists": None},
        {"lists": ["x", {"turn": 1}, {"turn": "?", "branch": 1, "items": []}]},
        {"lists": [{"turn": 1, "branch": 1, "items": [{"content": "a"}]}]},
    ],
)
def test_unreadable_saved_state_counts_as_no_list(saved):
    store = _store()
    agent = _agent(store, 1)
    _context(agent).set_state(STATE_KEY, saved)
    history = _bound(agent)
    assert history.current() == []
    history.replace(_items("fresh"))
    assert _names(history) == ["fresh"]


def test_without_a_context_there_is_no_list_and_nothing_fails():
    history = ListHistory()
    assert history.current() == []
    history.replace(_items("held"))
    assert _names(history) == ["held"]
