"""Unit tests for :mod:`kohakuterrarium.session.machines.holder`."""

from kohakuterrarium.session.machines.holder import ends_left_by, given_to, workers_of


def test_a_session_remembers_the_workers_it_leaves():
    meta = {"on_node": "w1"}
    for node, ends in (("w2", {"ann": 3}), ("_host", {"ann": 5}), ("w3", {"ann": 9})):
        meta = given_to(meta, node, ends)
    assert workers_of(meta) == ["w3", "w2", "w1"]
    left = [ends_left_by(meta, one) for one in ("w1", "w2", "w3", "_host")]
    assert left == [{"ann": 3}, {"ann": 5}, None, None]


def test_one_that_gets_it_back_has_not_lost_it():
    meta = given_to({"on_node": "w1"}, "w2", {"ann": 3})
    back = given_to(meta, "w1")
    assert workers_of(back) == ["w1", "w2"]
    assert ends_left_by(back, "w1") is None and ends_left_by(back, "w2") is None
    # Going on where it is changes nothing.
    assert given_to(meta, "w2", {"ann": 7}) == meta


def test_a_session_of_this_computer_has_no_worker():
    assert workers_of({}) == workers_of({"on_node": "_host"}) == []
    assert workers_of(given_to({}, "w1", {"ann": 1})) == ["w1"]
