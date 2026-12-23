"""Unit tests for :mod:`kohakuterrarium.session.store.owners`."""

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.owners import add_owners, owners_of
from kohakuterrarium.terrarium.session.coord import (
    merge_session_stores,
    split_session_store,
)


@pytest.fixture
def make(tmp_path):
    opened = []

    def make(name, *owners):
        store = SessionStore(str(tmp_path / f"{name}.kohakutr"))
        opened.append(store)
        store.init_meta(name, "agent", "/p", "/w", [name])
        store.append_event(name, "user_message", {"content": name})
        assert add_owners(store, owners) == sorted(owners)
        return store

    make.keep = opened.append
    yield make
    for store in opened:
        store.close()


def test_a_session_nobody_is_named_for_has_no_owner(make):
    store = make("s")
    assert owners_of(store.meta) == [] and "owners" not in store.load_meta()
    assert owners_of({"owners": "7"}) == owners_of({"owners": None}) == []
    assert add_owners(store, ["7"]) == add_owners(store, ["7"]) == ["7"]
    assert owners_of(store.load_meta()) == ["7"]


def test_forks_and_splits_keep_the_owner_and_merges_have_all(make, tmp_path):
    ann, ben, nobody = make("a", "1"), make("b", "2"), make("c")
    fork = ann.fork(str(tmp_path / "fork.kohakutr"), at_event_id=1)
    make.keep(fork)
    assert owners_of(fork.load_meta()) == ["1"]
    halves = split_session_store(
        ann, [tmp_path / "x.kohakutr", tmp_path / "y.kohakutr"]
    )
    for half in halves:
        make.keep(half)
        assert owners_of(half.load_meta()) == ["1"]
    for name, sources, owners in (
        ("both", [ann, ben], ["1", "2"]),
        ("late", [nobody, ben], ["2"]),
        ("none", [nobody], []),
    ):
        merged = merge_session_stores(sources, tmp_path / f"{name}.kohakutr")
        make.keep(merged)
        assert owners_of(merged.load_meta()) == owners


def test_what_a_manager_started_stays_its_own_but_for_forks(make, tmp_path):
    def mark(manager, *seen):
        return {"kind": "gem", "id": manager, "call": "", "seen": list(seen)}

    one, two, other, users = make("a"), make("b"), make("c"), make("d")
    one.meta["started_by"] = mark("ruby", "x")
    two.meta["started_by"] = mark("ruby", "x", "y")
    other.meta["started_by"] = mark("opal")
    make.keep(fork := one.fork(str(tmp_path / "fork.kohakutr"), at_event_id=1))
    assert "started_by" not in fork.load_meta()
    (part,) = split_session_store(one, [tmp_path / "part.kohakutr"])
    make.keep(part)
    assert part.load_meta()["started_by"] == mark("ruby", "x")
    assert one.load_meta()["started_by"] == mark("ruby", "x")
    for name, sources, wanted in (
        ("same", [one, two], mark("ruby", "x", "y")),
        ("users", [one, users], None),
        ("others", [one, other], None),
    ):
        merged = merge_session_stores(sources, tmp_path / f"{name}.kohakutr")
        make.keep(merged)
        assert merged.load_meta().get("started_by") == wanted
