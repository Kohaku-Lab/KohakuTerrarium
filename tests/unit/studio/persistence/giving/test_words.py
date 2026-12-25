"""What the user of a session did is told by name once the session is another's."""

import pytest

from kohakuterrarium.studio.persistence.giving.words import named_event, named_message

HUMAN = {"sender": "human", "sender_id": None}
MIA = {"sender": "mia", "sender_id": None}


@pytest.mark.parametrize(
    "before, after",
    [
        ({"type": "user_input_injected"}, {"said_by": "mia"}),
        # Of somebody who gave it before.
        ({"type": "user_message", "said_by": "ada"}, {}),
        ({"type": "activity:interrupt", "stopped_by": "user"}, {"said_by": "mia"}),
        ({"type": "activity:interrupt"}, {}),
        (
            {"type": "pearl_version", "made_by": "user", "change": {"kind": "edited"}},
            {"made_by": "creature", "by": "mia"},
        ),
        # The user deleted it, and it stays so.
        (
            {"type": "pearl_version", "made_by": "user", "change": {"kind": "deleted"}},
            {},
        ),
        ({"type": "memory_changed", "by": "user"}, {"by": "creature:mia"}),
        ({"type": "memory_changed", "by": "creature"}, {}),
        # A word in a channel, as the log of a listener has it.
        (
            {"type": "inbound_message", "channel": "team", "from": "human"}
            | {"notice": {**HUMAN, "quote": {"sender": "human", "text": "x"}}},
            {"from": "mia", "notice": {**MIA, "quote": {"sender": "mia", "text": "x"}}},
        ),
    ],
)
def test_an_event_says_who_it_was(before, after):
    assert named_event(before, "mia") == {**before, **after}


@pytest.mark.parametrize(
    "before, after",
    [
        ({**HUMAN, "quote": {"sender": "bob"}}, {**MIA, "quote": {"sender": "bob"}}),
        # A creature called so has an id.
        (
            {"sender": "human", "sender_id": "c1"},
            {"sender": "human", "sender_id": "c1"},
        ),
    ],
)
def test_a_word_in_a_channel_says_who_it_was(before, after):
    assert named_message(before, "mia") == after
