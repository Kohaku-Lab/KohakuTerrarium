"""Which record names of a file belong to one creature's history."""

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.joined.chains import (
    Chain,
    chain_from_record,
    live_creatures,
)
from tests.unit.session.store.joined.conftest import said


def _names(path):
    store = SessionStore.open_readonly(path)
    try:
        return store.joined.later_names()
    finally:
        store.close(update_status=False)


@pytest.mark.parametrize(
    "turns,creatures,expected",
    [
        pytest.param(
            [("alpha", 1, "a"), ("gamma", 2, "b")],
            [("alpha_0011aabb", "gamma", "alpha")],
            {"alpha": ["gamma"]},
            id="renamed-once",
        ),
        pytest.param(
            [("alpha", turn, str(turn)) for turn in range(1, 41)]
            + [("gamma", 41, "last")],
            [("alpha_0011aabb", "gamma", "alpha")],
            {"alpha": ["gamma"]},
            id="renamed-after-a-long-talk",
        ),
        pytest.param(
            [("alpha", 1, "a"), ("beta", 2, "b"), ("gamma", 3, "c")],
            [("alpha_0011aabb", "gamma", "alpha")],
            {"alpha": ["beta", "gamma"]},
            id="renamed-twice",
        ),
        pytest.param(
            [("alpha", 1, "a"), ("beta", 2, "b"), ("alpha", 3, "c")],
            [("alpha_0011aabb", "alpha", "alpha")],
            {"alpha": ["beta"]},
            id="renamed-back",
        ),
        pytest.param(
            [("alpha", 1, "a"), ("gamma", 1, "a again", 2)],
            [("alpha_0011aabb", "gamma", "alpha")],
            {"alpha": ["gamma"]},
            id="regenerated-after-the-rename",
        ),
        pytest.param(
            [("alpha", 1, "a"), ("beta", 1, "b")],
            [("alpha_0011aabb", "alpha", "alpha"), ("beta_0011aabb", "beta", "beta")],
            {},
            id="two-creatures",
        ),
        pytest.param(
            [("alpha", 1, "a"), ("beta", 1, "b"), ("beta", 2, "c")],
            [("beta_0011aabb", "beta", "beta")],
            {},
            id="another-creature-was-removed",
        ),
        pytest.param(
            [("alpha", 1, "a"), ("beta", 1, "b"), ("gamma", 2, "c")],
            [("x_0011aabb", "gamma", "x")],
            {},
            id="two-possible-beginnings",
        ),
        pytest.param(
            [("alpha", 1, "a"), ("beta", 1, "b"), ("gamma", 2, "c")],
            [("alpha_0011aabb", "gamma", "alpha")],
            {"alpha": ["gamma"]},
            id="origin-decides-between-two-beginnings",
        ),
    ],
)
def test_histories_are_joined_only_when_one_continues_the_other(
    saved, turns, creatures, expected
):
    path = saved(turns, *creatures)
    assert _names(path) == expected
    store = SessionStore(path)
    try:
        for head in expected:
            wanted = [t[2] for t in turns if t[0] in (head, *expected[head])]
            assert said(store, head) == wanted
        if not expected:
            for name in {t[0] for t in turns}:
                assert said(store, name) == [t[2] for t in turns if t[0] == name]
    finally:
        store.close(update_status=False)


def test_a_renamed_creature_that_never_spoke_again_keeps_its_history(saved):
    def renamed_and_stopped(store):
        rows = [{"role": "system", "content": "s"}, {"role": "user", "content": "a"}]
        store.save_conversation("gamma", rows)

    path = saved(
        [("alpha", 1, "a")],
        ("alpha_0011aabb", "gamma", "alpha"),
        extra=renamed_and_stopped,
    )
    assert _names(path) == {"alpha": ["gamma"]}


def test_records_and_manifests_of_other_shapes_are_ignored():
    chain = Chain(["b"], [["a", 0, 3], ["b", 0, 1]])
    assert chain_from_record(chain.to_record()) == chain
    for raw in (
        None,
        {"names": "b", "segments": []},
        {"names": ["b"], "segments": None},
        {"names": ["b"], "segments": [["a", 0]]},
        {"names": ["b"], "segments": [["a", "0", 3]]},
    ):
        assert chain_from_record(raw) is None
    assert live_creatures(None) == {}
    assert live_creatures({"creatures": ["x", {"name": 3}]}) == {}
