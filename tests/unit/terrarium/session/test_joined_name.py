import pytest

from kohakuterrarium.terrarium.session.joined_name import (
    Named,
    is_chosen,
    name_that_stays,
)

TEAM = {"terrarium_name": "Port", "agents": ["ann", "bob"]}


@pytest.mark.parametrize(
    ("meta", "chosen"),
    [
        ({}, False),
        ({"name": "Port"}, False),
        ({"name": "ann"}, False),
        ({"name": "Port · ann", "split_name": ["Port", "Port · ann"]}, False),
        ({"name": "My finds"}, True),
        ({"name": "My finds", "split_name": ["Port", "Port · ann"]}, True),
        ({"name": "ann", "name_by": ["ann", "user"]}, True),
        ({"name": "Port #2", "name_by": ["Port #2", "kt"]}, False),
        ({"name": "My finds", "name_by": ["Port #2", "kt"]}, True),
    ],
)
def test_who_named_a_session_also_one_of_an_earlier_kt(meta, chosen):
    assert is_chosen({**TEAM, **meta}) is chosen


@pytest.mark.parametrize(
    ("sides", "into", "stays"),
    [
        ([Named("a", "ann", size=1), Named("b", "Port", size=3)], "a", "ann"),
        ([Named("a", "ann"), Named("b", "Mine", chosen=True)], "a", "Mine"),
        ([Named("a", "ann", size=1), Named("b", "Port", size=3)], "", "Port"),
        (
            [Named("a", "ann", created="2026-2"), Named("b", "Port", created="2026-1")],
            "",
            "Port",
        ),
        (
            [
                Named("a", "ann", size=9),
                Named("b", "Mine", True),
                Named("c", "My", True),
            ],
            "c",
            "My",
        ),
    ],
)
def test_the_name_a_joined_session_keeps(sides, into, stays):
    assert name_that_stays(sides, into).name == stays
