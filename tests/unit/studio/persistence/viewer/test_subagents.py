"""Which saved run of a sub-agent a call in the page opens."""

from contextlib import closing

import pytest

from kohakuterrarium.errors import ConflictError, NotFoundError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.viewer.subagents import (
    build_subagent_conversation_payload,
    build_subagent_runs_payload,
)

ONE, TWO = "agent_explore_11111111", "agent_explore_22222222"


@pytest.fixture
def store(tmp_path):
    with closing(SessionStore(str(tmp_path / "s.kohakutr"))) as store:
        store.init_meta("s", "terrarium", "/p", "/w", ["a", "b"])
        yield store


def _ran(store, run, said, job="", parent="a"):
    """A run of ``explore``; without a job it is one of an older KT."""
    about = {"task": said, "success": True} | ({"job_id": job} if job else {})
    answer = {"role": "assistant", "content": said}
    store.save_subagent(parent, "explore", run, about, messages=[answer])


def _opened(store, **asked):
    asked = {"parent": "a", "job_id": ONE, "name": "explore", "run": None} | asked
    return build_subagent_conversation_payload(store, "s", **asked)


def _listed(store, **asked):
    asked = {"parent": None, "name": None, "job_id": ONE} | asked
    runs = build_subagent_runs_payload(store, "s", **asked)["runs"]
    return [(row["parent"], row["run"]) for row in runs]


@pytest.mark.parametrize(
    "beside", [{}, {"parent": "renamed", "name": "stale", "run": 99}]
)
def test_the_job_says_which_one_whatever_stands_beside_it(store, beside):
    _ran(store, 0, "first", ONE)
    _ran(store, 1, "second", TWO)
    opened = _opened(store, **beside)
    assert (opened["parent"], opened["name"], opened["run"]) == ("a", "explore", 0)
    assert opened["messages"][-1]["content"] == "first"
    assert (opened["live"], opened["can_receive"]) == (False, False)
    assert _listed(store, parent="a", job_id=None) == [("a", 0), ("a", 1)]


def test_one_job_of_two_creatures_is_for_the_user_to_choose(store):
    for parent in ("a", "b"):
        _ran(store, 0, parent, ONE, parent)
    with pytest.raises(ConflictError):
        _opened(store)
    assert _listed(store) == [("a", 0), ("b", 0)]


def test_a_run_without_a_job_is_opened_when_it_is_the_only_one(store):
    with pytest.raises(NotFoundError):
        _opened(store)
    _ran(store, 0, "legacy one")
    assert _opened(store)["run"] == 0
    _ran(store, 1, "legacy two")
    _ran(store, 2, "of today", TWO)
    with pytest.raises(ConflictError):
        _opened(store)
    assert _listed(store, parent="a", name="explore") == [("a", 0), ("a", 1)]
