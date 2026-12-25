"""Unit tests for :mod:`kohakuterrarium.session.machines.holder`."""

from kohakuterrarium.session.machines.holder import (
    ends_left_by,
    given_to,
    members_at,
    name_team,
    workers_of,
)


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


def test_a_session_tells_the_team_of_an_earlier_moment():
    """A branch would lack a machine whose creatures were all removed since."""
    desk, shed = {"sid": "d", "on_node": "desk"}, {"sid": "s", "on_node": "shed"}
    meta = {}
    name_team(meta, [desk], 10.0)
    name_team(meta, [desk, shed], 20.0)
    name_team(meta, [desk, shed], 25.0)
    name_team(meta, [], 30.0)
    then = {at: members_at(meta, at) for at in (5, 10, 20, 29, 30)}
    assert then == {5: [], 10: [desk], 20: [desk, shed], 29: [desk, shed], 30: []}


def test_the_new_file_of_a_split_does_not_say_that_it_was_alone_before():
    desk = {"sid": "d", "on_node": "desk"}
    meta = {"split_at": 40.0}
    name_team(meta, [desk], 41.0)
    assert members_at(meta, 30.0) == [desk]
