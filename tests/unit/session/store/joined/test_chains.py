"""Which record names of a file belong to one creature's history."""

import pytest

from kohakuterrarium.session.store.joined.chains import (
    Chain,
    chain_from_record,
    live_creatures,
)
from tests.unit.session.store.joined.conftest import said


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
    saved, open_store, turns, creatures, expected
):
    path = saved(turns, *creatures)
    assert open_store(path, read_only=True).joined.later_names() == expected
    store = open_store(path)
    for head in expected or {name for name, *_ in turns}:
        names = {head, *expected.get(head, [])}
        assert said(store, head) == [t[2] for t in turns if t[0] in names]


@pytest.mark.parametrize(
    ("first", "joined"),
    [
        ("user_input", {}),
        ("user_message", {}),
        ("processing_start", {}),
        ("tool_result", {"alpha": ["gamma"]}),
    ],
)
def test_a_turn_that_begins_again_is_of_another_creature(
    saved, open_store, first, joined
):
    """Rows that go on with a turn are of the creature that began it."""

    def spoke(store):
        store.append_event("gamma", first, {}, turn_index=1, branch_id=1)

    creature = ("x_0011aabb", "gamma", "x")
    path = saved([("alpha", 1, "a")], creature, extra=spoke)
    assert open_store(path, read_only=True).joined.later_names() == joined


def test_a_renamed_creature_that_never_spoke_again_keeps_its_history(saved, open_store):
    def renamed_and_stopped(store):
        rows = [{"role": "system", "content": "s"}, {"role": "user", "content": "a"}]
        store.save_conversation("gamma", rows)

    creature = ("alpha_0011aabb", "gamma", "alpha")
    path = saved([("alpha", 1, "a")], creature, extra=renamed_and_stopped)
    store = open_store(path, read_only=True)
    assert store.joined.later_names() == {"alpha": ["gamma"]}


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
