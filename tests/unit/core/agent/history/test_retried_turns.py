"""Answering a named turn again keeps what ``/regen`` keeps."""

import pytest

from kohakuterrarium.builtins.user_commands.clear import ClearCommand
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.session.history.raw import UserMessageSelector
from tests.helpers.queued_turns import CALL_GATE, queued_turns, typed_contents
from tests.unit.core.agent.history.test_regenerated_compacted_turns import compact
from tests.unit.core.agent.history.test_regenerated_turns import (
    TURNS,
    a_message_that_joins,
    a_message_that_wakes,
    live,
    new_store,
    saved,
    say,
    store as store,
)
from tests.unit.core.agent.turn.test_inbound import deliver

NOTE = "[direct from lead] by the way"
JOINED = "[direct from ann] note"
WOKEN = [
    ("user", "hi"),
    ("assistant", "hello"),
    ("user", "question"),
    ("assistant", "early"),
    ("user", NOTE),
]


def target(turns):
    """The first branch of the second turn, named the way a page does."""
    [event] = turns.agent.session_store.user_message_events("queued", 2, 1)
    return UserMessageSelector(event["event_id"], 2, 1)


WAYS = {
    "turn": lambda turns: {"turn_index": 2},
    "turn and view": lambda turns: {"turn_index": 2, "branch_view": {1: 1, 2: 1}},
    "target": lambda turns: {"target": target(turns), "turn_index": 2},
    "clear": lambda turns: {"target": target(turns), "on_busy": "clear"},
}


async def retry(turns, **named):
    await turns.agent.regenerate_last_response(**named)
    await turns.settle()


def rows(store, turn=2, branch=2):
    """What the log holds of one branch of a turn."""
    return [
        (row["type"], row["content"])
        for row in store.get_events("queued")
        if (row.get("turn_index"), row.get("branch_id")) == (turn, branch)
        and "content" in row
    ]


@pytest.fixture
def regenerated(tmp_path):
    """The conversation and the new branch in the log after ``/regen``."""

    async def run(turn):
        store = new_store(tmp_path, "reference")
        script = ["hello", *TURNS[turn], "again"]
        async with queued_turns(tmp_path, script, store=store) as turns:
            await say(turns, "hi")
            await turn(turns)
            await retry(turns)
            found = live(turns), rows(store)
        store.close()
        return found

    return run


@pytest.mark.parametrize("later", [(), ("go on",)], ids=["newest", "older"])
@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("turn", TURNS, ids=lambda turn: turn.__name__)
async def test_every_way_to_retry_is_that_of_regen(
    tmp_path, store, regenerated, turn, way, later
):
    script = ["hello", *TURNS[turn], *(["fine"] * len(later)), "again", "last"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        await say(turns, "hi")
        await turn(turns)
        for text in later:
            await say(turns, text)
        await retry(turns, **WAYS[way](turns))
        assert (live(turns), rows(store)) == await regenerated(turn)
        assert (turns.agent._turn_index, turns.agent._branch_id) == (2, 2)
        assert turns.agent._parent_branch_path == [(1, 1)]
        assert saved(store) == live(turns)
        await say(turns, "and now")
        assert live(turns)[-1] == ("assistant", "last")
        assert saved(store) == live(turns)


async def test_a_retried_turn_can_be_edited_and_retried_again(tmp_path, store):
    script = ["hello", CALL_GATE, "first", "fine", "second", "third", "fourth"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        await say(turns, "hi")
        await a_message_that_joins(turns)
        await say(turns, "go on")
        await retry(turns, turn_index=2)
        await retry(turns, turn_index=2, branch_view={2: 2})
        assert typed_contents(turns.agent) == ["hi", "question", JOINED]
        assert await turns.agent.edit_and_rerun(-1, "changed", turn_index=2)
        await turns.settle()
        assert typed_contents(turns.agent) == ["hi", "changed"]
        assert saved(store) == live(turns)


async def test_another_branch_is_retried_with_what_joined_it(tmp_path, store):
    """The shown branch is not the live one; the log tells what it held."""
    script = ["hello", "early", "first", "edited", "fine", "second", "third"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        await say(turns, "hi")
        await a_message_that_wakes(turns)
        await turns.agent.edit_and_rerun(-1, "other", turn_index=2)
        await turns.settle()
        await say(turns, "go on")
        await retry(turns, turn_index=2, branch_view={2: 1})
        assert live(turns) == [*WOKEN, ("assistant", "second")]
        assert saved(store) == live(turns)
        await retry(turns, target=target(turns))
        assert live(turns) == [*WOKEN, ("assistant", "third")]
        assert turns.agent._branch_id == 4
        assert saved(store) == live(turns)


@pytest.mark.parametrize("way", WAYS)
async def test_a_summary_of_later_turns_goes_with_them(tmp_path, store, way):
    script = ["hello", "early", "first", "fine", "THE SUMMARY", "again"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        await say(turns, "hi")
        await a_message_that_wakes(turns)
        await say(turns, "go on")
        await compact(turns)
        assert "question" not in typed_contents(turns.agent)
        await retry(turns, **WAYS[way](turns))
        assert live(turns) == [*WOKEN, ("assistant", "again")]
        assert saved(store) == live(turns)


async def test_a_running_turn_gives_way_to_an_older_one(tmp_path, store):
    script = ["hello", "early", "first", CALL_GATE, "again"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        await say(turns, "hi")
        await a_message_that_wakes(turns)
        await turns.start("go on")
        await retry(turns, target=target(turns), on_busy="clear")
        assert live(turns) == [*WOKEN, ("assistant", "again")]


async def test_a_running_turn_is_answered_again_with_what_joined(tmp_path, store):
    script = ["hello", "early", CALL_GATE, "again"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        await say(turns, "hi")
        await say(turns, "question")
        turns.gate.started.clear()
        deliver(turns, "by the way")
        await turns.gate.started.wait()
        await retry(turns, target=target(turns), on_busy="clear")
        assert live(turns) == [*WOKEN, ("assistant", "again")]
        assert saved(store) == live(turns)


async def test_without_a_session_the_messages_name_their_turn(tmp_path):
    script = ["hello", "early", "first", "fine", "again"]
    async with queued_turns(tmp_path, script) as turns:
        await say(turns, "hi")
        await a_message_that_wakes(turns)
        await say(turns, "go on")
        await retry(turns, turn_index=9)
        assert live(turns)[-1] == ("assistant", "fine")
        await retry(turns, turn_index=2)
        assert live(turns) == [*WOKEN, ("assistant", "again")]


async def test_a_retry_after_a_cleared_context_brings_the_turn_back(tmp_path, store):
    script = ["hello", "early", "first", "fine", "again"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        await say(turns, "hi")
        await a_message_that_wakes(turns)
        await ClearCommand().execute("--force", UserCommandContext(agent=turns.agent))
        await say(turns, "go on")
        await retry(turns, turn_index=2)
        assert live(turns) == [*WOKEN, ("assistant", "again")]
        assert saved(store) == live(turns)


async def cleared(turns):
    await ClearCommand().execute("--force", UserCommandContext(agent=turns.agent))


async def rewound(turns):
    """Back to the end of the first turn."""
    messages = turns.agent.controller.conversation.get_messages()
    texts = [message.content for message in messages]
    await turns.agent.rewind_to(texts.index("question"))


@pytest.mark.parametrize("gone", [cleared, rewound])
@pytest.mark.parametrize("way", WAYS)
async def test_the_newest_turn_comes_back_when_it_left(tmp_path, store, gone, way):
    script = ["hello", "early", "first", "again"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        await say(turns, "hi")
        await a_message_that_wakes(turns)
        await gone(turns)
        await retry(turns, **WAYS[way](turns))
        assert live(turns) == [*WOKEN, ("assistant", "again")]
        assert turns.agent._branch_id == 2
        assert saved(store) == live(turns)


@pytest.mark.parametrize("way", WAYS)
async def test_a_summary_before_the_answer_stays(tmp_path, store, way):
    script = ["hello", "early", "first", "THE SUMMARY", "again"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        await say(turns, "hi")
        await a_message_that_wakes(turns)
        await compact(turns)
        held = live(turns)[:-1]
        await retry(turns, **WAYS[way](turns))
        assert live(turns) == [*held, ("assistant", "again")]
        assert held[0][1].endswith("THE SUMMARY")
        assert saved(store) == live(turns)


async def test_a_view_from_another_machine_has_text_keys(tmp_path, store):
    script = ["hello", "early", "first", "fine", "again"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        await say(turns, "hi")
        await a_message_that_wakes(turns)
        await say(turns, "go on")
        await retry(turns, turn_index=2, branch_view={"1": 1, "2": 1})
        assert live(turns) == [*WOKEN, ("assistant", "again")]
