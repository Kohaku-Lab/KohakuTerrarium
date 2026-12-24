"""The display name a saved session gets when it is resumed."""

import pytest

from kohakuterrarium.terrarium.session.shown_name import name_in_meta


@pytest.mark.parametrize(
    "meta, creatures, expected",
    [
        ({"name": "chosen", "terrarium_name": "team", "agents": ["a"]}, [], "chosen"),
        ({"terrarium_name": "team", "agents": ["a"]}, [{"name": "x"}], "team"),
        ({"session_id": "graph_1", "agents": ["a"]}, [{"name": "Ada"}], "Ada"),
        ({"agents": ["a", "b"]}, [{"name": "x"}, {"name": "y"}], "a"),
        ({"session_id": "graph_1"}, [], "saved"),
    ],
)
def test_the_name_people_know_comes_first(meta, creatures, expected):
    assert name_in_meta(meta, "saved", creatures=creatures) == expected
