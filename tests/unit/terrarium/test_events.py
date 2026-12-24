"""Which events a subscriber of the engine gets, and the older names of a root."""

import pytest

from kohakuterrarium.terrarium.events import (
    EngineEvent,
    EventFilter,
    EventKind,
    RootAssignment,
)

_EVENT = EngineEvent(
    kind=EventKind.CHANNEL_MESSAGE, creature_id="c", graph_id="g", channel="ch"
)


@pytest.mark.parametrize(
    "wanted, matches",
    [
        ({}, True),
        ({"kinds": {EventKind.CHANNEL_MESSAGE}}, True),
        ({"kinds": {EventKind.CREATURE_STOPPED}}, False),
        ({"creature_ids": {"c"}}, True),
        ({"creature_ids": {"other"}}, False),
        ({"graph_ids": {"g"}}, True),
        ({"graph_ids": {"other"}}, False),
        ({"channels": {"ch"}}, True),
        ({"channels": {"other"}}, False),
        ({"creature_ids": {"c"}, "graph_ids": {"g"}, "channels": {"ch"}}, True),
        ({"creature_ids": {"c"}, "graph_ids": {"g"}, "channels": {"other"}}, False),
    ],
)
def test_a_filter_lets_through_what_meets_all_of_it(wanted, matches):
    assert EventFilter(**wanted).matches(_EVENT) is matches


@pytest.mark.parametrize(
    "given, root, listened",
    [
        ({"creature_id": "older"}, "older", []),
        ({"root_id": "new", "creature_id": "older"}, "new", []),
        ({"root_id": "new", "channels": ["ch"]}, "new", ["ch"]),
    ],
)
def test_a_root_assignment_takes_the_older_names(given, root, listened):
    made = RootAssignment(graph_id="g", **given)
    assert (made.root_id, made.channels_listened) == (root, listened)


class TestEventFilterMatches:

    def test_empty_matches_all(self):
        f = EventFilter()
        assert f.matches(EngineEvent(kind=EventKind.CHANNEL_MESSAGE))
        assert f.matches(
            EngineEvent(
                kind=EventKind.CREATURE_STOPPED,
                creature_id="c",
                graph_id="g",
                channel="ch",
            )
        )
