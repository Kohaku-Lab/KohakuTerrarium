"""What was rewound stays away, whether a resume reads the checkpoint or the log."""

import pytest

from kohakuterrarium.core.conversation.locator import place_in_turn
from kohakuterrarium.session.history.replay import REWOUND_EVENT, replay_conversation
from tests.helpers.creatures.queued_turns import CALL_GATE, queued_turns
from tests.unit.core.agent.history.test_regenerated_turns import (
    a_message_that_wakes,
    a_tool,
    live,
    saved,
    say,
    store as store,
)
from tests.unit.core.agent.turn.test_inbound import deliver, rebuilt

GO_ON = [("user", "go on"), ("assistant", "later")]


def rewinds(store):
    return [
        (event["turn"], event["kept"], event["messages_removed"])
        for event in store.get_events("queued")
        if event["type"] == REWOUND_EVENT
    ]


@pytest.mark.parametrize("back", [1, 3], ids=["the answer", "both answers"])
async def test_a_rewound_part_of_a_turn_stays_away(tmp_path, store, back):
    script = ["hello", "early", "first", "later"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        await say(turns, "hi")
        await a_message_that_wakes(turns)
        messages = turns.agent.controller.conversation.get_messages()
        kept = live(turns)[:-back]
        await turns.agent.rewind_to(len(messages) - back)
        await turns.settle()
        assert live(turns) == rebuilt(store) == saved(store) == kept
        assert rewinds(store) == [(2, 4 - back, back)]
        await say(turns, "go on")
        assert live(turns) == rebuilt(store) == saved(store) == [*kept, *GO_ON]


@pytest.mark.parametrize("turn", [a_tool, a_message_that_wakes])
async def test_a_regenerated_turn_that_was_rewound_stays_away(tmp_path, store, turn):
    script = ["hello", "early", "first", "second", "later"]
    if turn is a_tool:
        script[1] = CALL_GATE
    async with queued_turns(tmp_path, script, store=store) as turns:
        await say(turns, "hi")
        await turn(turns)
        await turns.agent.regenerate_last_response()
        await turns.settle()
        # The system prompt and the first turn.
        await turns.agent.rewind_to(3)
        await turns.settle()
        first = [("user", "hi"), ("assistant", "hello")]
        assert live(turns) == rebuilt(store) == saved(store) == first
        await say(turns, "go on")
        assert live(turns) == rebuilt(store) == saved(store) == [*first, *GO_ON]


async def test_a_creature_no_user_wrote_to_can_be_rewound(tmp_path, store):
    async with queued_turns(tmp_path, ["one", "two"], store=store) as turns:
        for text in ("a task", "more"):
            deliver(turns, text)
            await turns.settle()
        kept = live(turns)[:2]
        await turns.agent.rewind_to(3)
        await turns.settle()
        assert live(turns) == rebuilt(store) == kept
        assert rewinds(store) == [(None, 2, 2)]


async def test_a_rewind_that_removes_nothing_is_not_noted(tmp_path, store):
    async with queued_turns(tmp_path, ["hello"], store=store) as turns:
        await say(turns, "hi")
        await turns.agent.rewind_to(99)
        assert rewinds(store) == []


def _event(number, kind, at, /, **fields):
    return {
        "type": kind,
        "event_id": number,
        "turn_index": at,
        "branch_id": 1,
        "parent_branch_path": [(t, 1) for t in range(1, at)],
        **fields,
    }


def test_a_turn_that_is_not_found_loses_as_many_messages_as_were_removed():
    events = [
        _event(1, "user_message", 1, content="hi"),
        _event(2, "text_chunk", 1, content="hello"),
        _event(3, "processing_end", 1),
        _event(4, REWOUND_EVENT, 1, **{"turn": 7, "kept": 0, "messages_removed": 1}),
        _event(5, "user_message", 2, content="go on"),
    ]
    assert [m["content"] for m in replay_conversation(events)] == ["hi", "go on"]


def test_the_place_of_messages_outside_every_turn():
    assert place_in_turn([], 0) == (None, 0)
