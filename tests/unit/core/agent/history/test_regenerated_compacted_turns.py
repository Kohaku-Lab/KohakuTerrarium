"""What the model gets when a turn that was compacted is answered again."""

import pytest

from kohakuterrarium.core.agent.history.last_answer import summary_tells_answer
from kohakuterrarium.core.compact.splice import REATTACHED
from kohakuterrarium.core.compact.words import without_words
from kohakuterrarium.core.events import create_tool_complete_event
from kohakuterrarium.llm.message import create_message
from tests.helpers.creatures.queued_turns import CALL_GATE, queued_turns
from tests.unit.core.agent.history.test_regenerated_turns import (
    a_message_that_wakes,
    live,
    saved,
    say,
    store as store,
    with_tool,
)
from tests.unit.core.agent.turn.test_inbound import deliver, message_from

SUMMARY = "[Previous context summary (compact round 1)]\n\nTHE SUMMARY"
NOTE = "[direct from lead] by the way"


async def compact(turns, *, budget=None):
    """Summarize all but the last message of a person, or all beyond ``budget``."""
    manager = turns.agent.compact_manager
    manager.config.keep_recent_turns = 1
    if budget:
        manager.config.max_tokens = budget
    assert manager.trigger_compact()
    await manager.wait_for_current()
    assert manager._compact_count == 1


async def again(turns):
    await turns.agent.regenerate_last_response()
    await turns.settle()


async def test_a_summary_of_what_came_before_the_answer_stays(tmp_path, store):
    script = ["hello", "early", "first", "THE SUMMARY", "second", "later"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        await say(turns, "hi")
        await a_message_that_wakes(turns)
        await compact(turns)
        told, *behind = live(turns)
        assert (told[0], without_words(told[1])) == ("assistant", SUMMARY)
        assert behind == [("user", NOTE), ("assistant", "first")]
        await again(turns)
        kept = [told, ("user", NOTE), ("assistant", "second")]
        assert live(turns) == saved(store) == kept
        await say(turns, "go on")
        assert live(turns) == [*kept, ("user", "go on"), ("assistant", "later")]
        assert saved(store) == live(turns)


async def test_messages_a_summary_swallowed_with_the_answer_return(tmp_path, store):
    """The summary tells of the answer that is taken back, so the log is read.

    Each returns once and in order, as one message or several: that depends on whether
    the tool ended before the user's words came, which let it go on in the background.
    """
    long = "words " * 4000
    script = ["hello", "early", CALL_GATE, f"first {long}", "THE SUMMARY", "second"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        await say(turns, "hi")
        await say(turns, "question")
        deliver(turns, "by the way")
        await turns.gate.started.wait()
        turns.send(message_from("ann", "note"), "and this")
        turns.gate.release.set()
        await turns.settle()
        await compact(turns, budget=4000)
        assert without_words(live(turns)[0][1]) == SUMMARY
        await again(turns)
        assert live(turns) == saved(store)
        *before, early, second = live(turns)[:4] + live(turns)[-1:]
        assert before == [("user", "hi"), ("assistant", "hello"), ("user", "question")]
        assert (early, second) == (("assistant", "early"), ("assistant", "second"))
        returned = live(turns)[4:-1]
        assert {role for role, _text in returned} == {"user"}
        texts = "\n\n".join(text for _role, text in returned).split("\n\n")
        messages = [text for text in texts if not text.startswith("[Tool gate_")]
        assert messages == [NOTE, "[direct from ann] note", "and this"]


async def test_the_question_of_a_swallowed_answer_is_asked_once(tmp_path, store):
    long = "words " * 4000
    script = ["hello", CALL_GATE, f"first {long}", "THE SUMMARY", "second"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        await say(turns, "hi")
        await with_tool(turns, "question")
        await compact(turns, budget=4000)
        await again(turns)
        assert live(turns) == saved(store)
        assert live(turns) == [
            ("user", "hi"),
            ("assistant", "hello"),
            ("user", "question"),
            ("assistant", "second"),
        ]


async def test_a_turn_without_the_user_can_be_answered_again(tmp_path, store):
    script = ["one", "two", "THE SUMMARY", "again"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        for text in ("a task", "by the way"):
            deliver(turns, text)
            await turns.settle()
        await compact(turns)
        await again(turns)
        assert live(turns) == [
            ("assistant", SUMMARY),
            ("user", NOTE),
            ("assistant", "again"),
        ]
        kept = store.load_conversation("queued")
        assert [m["content"] for m in kept[1:]] == [text for _, text in live(turns)]


async def test_a_finished_job_is_still_known(tmp_path, store):
    script = ["hello", "early", "first", "THE SUMMARY", "second"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        await say(turns, "hi")
        await say(turns, "question")
        turns.send(create_tool_complete_event("bash_1", "built"))
        await turns.settle()
        await compact(turns)
        before = live(turns)
        await again(turns)
        assert live(turns) == [*before[:-1], ("assistant", "second")]
        assert saved(store) == live(turns)


@pytest.mark.parametrize(
    "told, tells",
    [
        ({REATTACHED: False}, False),
        ({REATTACHED: True}, True),
        ({"compact_source_path": [[1, 1]]}, False),
        ({"compact_source_path": [[1, 1], [2, 1]]}, True),
        ({}, True),
    ],
    ids=["before it", "put back", "old, other turns", "old, this turn", "unknown"],
)
def test_whether_a_summary_tells_of_the_answer(told, tells):
    told = {"compact_summary": True, **told}
    summary = create_message("assistant", SUMMARY, metadata=told)
    question = create_message("user", "question")
    answer = create_message("assistant", "first")
    messages = [create_message("system", "s"), summary, question, answer, question]
    assert summary_tells_answer(messages, 2, 2) is tells
    assert summary_tells_answer(messages, 4, 2) is False
    assert summary_tells_answer(messages, -1, 2) is True
    assert summary_tells_answer(messages[:1], -1, 2) is False
