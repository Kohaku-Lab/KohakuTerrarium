import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.session.split_name import (
    base_name,
    keep_name,
    name_joined,
    name_split_off,
)


@pytest.fixture
def store(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    yield store
    store.close()


def test_the_old_name_and_who_is_in_it(store):
    name_split_off(store, "Harbour", ["scout"])
    assert store.meta["name"] == "Harbour · scout"
    name_split_off(store, "Harbour", ["scout", "ann", "bob"])
    assert store.meta["name"] == "Harbour · scout +2"


def test_splitting_again_starts_from_the_first_name(store):
    name_split_off(store, "Harbour", ["scout", "ann"])
    assert base_name(store.load_meta(), {"scout", "ann"}) == "Harbour"
    store.meta["name"] = "My finds"
    assert base_name(store.load_meta(), {"scout", "ann"}) == "My finds"


def test_a_session_called_like_its_creature_has_no_name_to_pass_on(store):
    meta = {"name": "keeper"}
    assert base_name(meta, {"keeper", "scout"}) == ""
    assert base_name({**meta, "terrarium_name": "Port"}, {"keeper"}) == "Port"
    assert base_name({"terrarium_name": "Port"}, set()) == "Port"
    name_split_off(store, "", ["scout"])
    assert "name" not in store.load_meta()


def test_the_part_that_goes_on_keeps_its_name(store):
    keep_name(store, {"name": "Harbour", "agents": ["keeper"]})
    assert store.meta["name"] == "Harbour"
    assert base_name(store.load_meta(), ()) == "Harbour"


def test_joined_with_the_old_session_it_has_the_old_name(store):
    name_split_off(store, "Harbour", ["scout"])
    name_joined(
        store, [{"name": "Else"}, {"name": "x", "split_name": ["Harbour", "x"]}]
    )
    assert store.meta["name"] == "Harbour · scout"
    name_joined(store, [{"terrarium_name": "Harbour"}])
    assert store.meta["name"] == "Harbour"
    assert base_name(store.load_meta(), ()) == "Harbour"


def test_a_name_the_user_gave_stays_when_it_is_joined(store):
    name_split_off(store, "Harbour", ["scout"])
    store.meta["name"] = "My finds"
    name_joined(store, [{"name": "Harbour"}])
    assert store.meta["name"] == "My finds"
