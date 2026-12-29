"""A regenerated turn and everything after it survive closing and resuming."""

import pytest

from kohakuterrarium.core.events import create_tool_complete_event
from kohakuterrarium.session.resume.resume import SavedConversation
from kohakuterrarium.session.store import SessionStore
from tests.helpers.creatures.queued_turns import CALL_GATE, queued_turns, typed_contents
from tests.unit.core.agent.turn.test_inbound import deliver, message_from


def new_store(tmp_path, name):
    opened = SessionStore(tmp_path / f"{name}.kohakutr")
    opened.init_meta(
        session_id=name,
        config_type="agent",
        config_path="",
        pwd=str(tmp_path),
        agents=["queued"],
    )
    return opened


@pytest.fixture
def store(tmp_path):
    opened = new_store(tmp_path, "again")
    yield opened
    opened.close()


def saved(store):
    """Role and text of every message a resume gives the model; read like one, on the
    thread of the store, behind the rows that wait there."""

    def read():
        return SavedConversation(store, "queued").line["messages"]

    return _plain(store.submit(read).result())


def _plain(messages):
    return [(m["role"], m["content"]) for m in messages if m["role"] != "system"]


def live(turns):
    return _plain(turns.agent.controller.conversation.to_messages())


async def say(turns, text):
    turns.send(text)
    await turns.settle()


async def with_tool(turns, text, *joining):
    """A turn that calls the gate; ``joining`` events come while it is closed."""
    await turns.start(text)
    turns.send(*joining)
    turns.gate.release.set()
    await turns.settle()


async def a_tool(turns):
    await with_tool(turns, "question")


async def a_message_that_wakes(turns):
    await say(turns, "question")
    deliver(turns, "by the way")
    await turns.settle()


async def a_message_that_joins(turns):
    await with_tool(turns, "question", message_from("ann", "note"))


async def the_user_who_adds_something(turns):
    """The tool ends in the background just before the message joins."""
    await turns.start("question")
    await turns.join("and this")


async def the_user_who_is_answered_first(turns):
    """The tool ends in the background after the answer to the message."""
    await turns.start("question")
    await turns.join_first("and this")


async def a_finished_job(turns):
    await say(turns, "question")
    turns.send(create_tool_complete_event("bash_1", "built"))
    await turns.settle()


TURNS = {
    a_tool: [CALL_GATE, "first"],
    a_message_that_wakes: ["early", "first"],
    a_message_that_joins: [CALL_GATE, "first"],
    the_user_who_adds_something: [CALL_GATE, "first"],
    the_user_who_is_answered_first: [CALL_GATE, "early", "first"],
    a_finished_job: ["early", "first"],
}


@pytest.mark.parametrize("tool_format", ["bracket", "xml"])
@pytest.mark.parametrize("turn", TURNS, ids=lambda turn: turn.__name__)
async def test_a_resume_reads_what_the_model_had(tmp_path, store, turn, tool_format):
    script = ["hello", *TURNS[turn], "second", "later"]
    if tool_format == "xml":
        script = ["<gate></gate>" if one == CALL_GATE else one for one in script]
    async with queued_turns(
        tmp_path, script, store=store, tool_format=tool_format
    ) as turns:
        await say(turns, "hi")
        await turn(turns)
        await turns.agent.regenerate_last_response()
        await turns.settle()
        assert saved(store) == live(turns)
        await say(turns, "go on")
        assert live(turns)[-3:] == [
            ("assistant", "second"),
            ("user", "go on"),
            ("assistant", "later"),
        ]
        assert "question" in typed_contents(turns.agent)
        assert saved(store) == live(turns)


async def test_results_of_a_tool_are_not_a_question(tmp_path, store):
    async with queued_turns(
        tmp_path, [CALL_GATE, "first", "second"], store=store
    ) as turns:
        await a_tool(turns)
        await turns.agent.regenerate_last_response()
        await turns.settle()
        assert live(turns) == [("user", "question"), ("assistant", "second")]


async def test_what_the_user_added_stays_on_the_new_branch(tmp_path, store):
    async with queued_turns(
        tmp_path, [CALL_GATE, "first", "second"], store=store
    ) as turns:
        await the_user_who_adds_something(turns)
        await turns.agent.regenerate_last_response()
        await turns.settle()
        rows = [
            (row["type"], row["content"])
            for row in store.get_events("queued")
            if row.get("branch_id") == 2
            and row["type"] in ("user_message", "user_input_injected", "text_chunk")
        ]
        assert rows == [
            ("user_message", "question"),
            ("user_input_injected", "and this"),
            ("text_chunk", "second"),
        ]


async def test_the_question_can_be_edited_after_a_new_answer(tmp_path, store):
    """What the user added is no second question of the turn."""
    script = ["hello", CALL_GATE, "first", "second", "third"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        await say(turns, "hi")
        await the_user_who_adds_something(turns)
        await turns.agent.regenerate_last_response()
        await turns.settle()
        assert await turns.agent.edit_and_rerun(-1, "changed", turn_index=2)
        await turns.settle()
        assert typed_contents(turns.agent) == ["hi", "changed"]


async def test_positions_of_user_messages_do_not_count_tool_results(tmp_path, store):
    script = [CALL_GATE, "first", "later", "changed answer"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        await a_tool(turns)
        await say(turns, "go on")
        assert await turns.agent.edit_and_rerun(-1, "changed", user_position=1)
        await turns.settle()
        assert live(turns)[-3:] == [
            ("assistant", "first"),
            ("user", "changed"),
            ("assistant", "changed answer"),
        ]
