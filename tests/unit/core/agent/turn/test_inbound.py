"""Unit tests for :mod:`kohakuterrarium.core.agent.turn.inbound`.

Everything a creature is told by someone other than its user must be found in
its event log and in a conversation rebuilt from it.
"""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.agent.turn.inbound import (
    inbound_metadata,
    is_inbound,
)
from kohakuterrarium.core.conversation.locator import is_user_turn_message
from kohakuterrarium.core.conversation.slips import placed_slips
from kohakuterrarium.core.events import (
    EventNotice,
    TriggerEvent,
    create_creature_output_event,
    create_tool_complete_event,
    create_user_input_event,
)
from kohakuterrarium.modules.trigger.base import BaseTrigger
from kohakuterrarium.session.history.inbound import as_shown
from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.tools.deliver import deliver_direct
from tests.helpers.creatures.shown import ShownInOrder
from tests.helpers.waiting import wait_until
from tests.helpers.creatures.queued_turns import (
    CALL_GATE,
    queued_turns,
    typed_contents,
    user_contents,
)

LONG_TASK = "Find why the socket drops. " + "Detail. " * 60 + "END-OF-TASK"
TASK_AS_READ = f"[direct from lead] {LONG_TASK}"


@pytest.fixture
def store(tmp_path):
    opened = SessionStore(tmp_path / "inbound.kohakutr")
    opened.init_meta(
        session_id="inbound",
        config_type="agent",
        config_path="",
        pwd=str(tmp_path),
        agents=["queued"],
    )
    yield opened
    opened.close()


def deliver(turns, text, event_type="group_send"):
    target = SimpleNamespace(name="queued", agent=turns.agent)
    deliver_direct(SimpleNamespace(name="lead"), target, text, event_type)


def message_from(source, text):
    return create_creature_output_event(
        source=source,
        target="queued",
        content=text,
        source_event_type="group_send",
        prompt_override=f"[direct from {source}] {text}",
    )


def inbound_of(store):
    return [e for e in store.get_events("queued") if e["type"] == "inbound_message"]


def rebuilt(store):
    return [
        (message["role"], message["content"])
        for message in replay_conversation(store.get_events("queued"))
        if message["role"] != "system"
    ]


class TestRecordedMessages:
    async def test_the_first_task_is_recorded_once_and_in_full(self, tmp_path, store):
        async with queued_turns(tmp_path, ["found it"], store=store) as turns:
            deliver(turns, LONG_TASK, "group_add_node")
            await turns.settle()
            [event] = inbound_of(store)
            assert event["content"] == TASK_AS_READ
            assert event["from"] == "lead"
            assert event["event_type"] == "creature_output"
            assert event["source_event_type"] == "group_add_node"
            assert rebuilt(store) == [
                ("user", TASK_AS_READ),
                ("assistant", "found it"),
            ]

    async def test_a_message_taken_into_a_running_turn_is_recorded_once(
        self, tmp_path, store
    ):
        async with queued_turns(
            tmp_path, [CALL_GATE, "both read"], store=store
        ) as turns:
            await turns.start("TASK A")
            turns.send(message_from("ann", "one"), message_from("bob", "two"))
            turns.gate.release.set()
            await turns.settle()
            assert [e["from"] for e in inbound_of(store)] == ["ann", "bob"]
            users = [text for role, text in rebuilt(store) if role == "user"]
            assert users == [
                "TASK A",
                "[direct from ann] one\n\n[direct from bob] two",
            ]
            assert turns.llm.call_count == 2

    async def test_other_sources_are_recorded_as_the_model_reads_them(
        self, tmp_path, store
    ):
        async with queued_turns(tmp_path, ["a", "b"], store=store) as turns:
            turns.send(
                TriggerEvent(
                    type="channel_message",
                    content="raw",
                    context={"channel": "news", "sender": "ann"},
                    prompt_override="[news] ann: raw",
                )
            )
            await turns.settle()
            turns.send(TriggerEvent(type="timer", content="tick"))
            await turns.settle()
            first, second = inbound_of(store)
            assert (first["channel"], first["from"]) == ("news", "ann")
            assert second["content"] == "[timer] tick"
            assert not {"from", "channel"} & set(second)
            assert [text for role, text in rebuilt(store) if role == "user"] == (
                typed_contents(turns.agent)
            )

    async def test_one_record_holds_the_text_and_what_clients_show(
        self, tmp_path, store
    ):
        async with queued_turns(tmp_path, ["a", "b"], store=store) as turns:
            deliver(turns, LONG_TASK)
            await turns.settle()
            fired = {"trigger_id": "clock", "content": "tick"}
            turns.send(
                TriggerEvent(
                    type="creature_output",
                    content="tick",
                    notice=EventNotice("trigger_fired", "[clock]", fired),
                )
            )
            await turns.settle()
            rows = store.get_events("queued")
            types = [row["type"] for row in rows]
            assert types.count("inbound_message") == 2
            assert not {"activity:wire_inbound", "trigger_fired"} & set(types)
            direct, tick = [as_shown(row) for row in inbound_of(store)]
            assert (direct["type"], direct["from"]) == ("activity:wire_inbound", "lead")
            assert direct["content_preview"].startswith("Find why the socket drops.")
            assert direct["content"] == TASK_AS_READ
            assert (tick["type"], tick["trigger_id"]) == ("trigger_fired", "clock")
            assert tick["content"] == "tick"
            # A rerun keeps the notice on its own branch.
            await turns.agent.regenerate_last_response()
            await turns.settle()
            assert as_shown(inbound_of(store)[-1])["trigger_id"] == "clock"

    async def test_a_trigger_without_a_prompt_records_what_its_event_says(
        self, tmp_path, store
    ):
        class Hook(BaseTrigger):
            async def wait_for_trigger(self):
                if getattr(self, "sent", False):
                    await asyncio.Event().wait()
                self.sent = True
                return TriggerEvent(type="hook", content=LONG_TASK)

        async with queued_turns(tmp_path, ["a"], store=store) as turns:
            await turns.agent.trigger_manager.add(Hook(), "hook")
            await wait_until(lambda: inbound_of(store), what="the trigger")
            await turns.settle()
            [fired] = map(as_shown, inbound_of(store))
            assert fired["trigger_id"] == "hook"
            assert fired["content"].endswith(LONG_TASK)

    async def test_the_record_stands_between_the_two_replies(self, tmp_path, store):
        """A message that came while a reply without a tool call was written."""

        class Interrupting(ShownInOrder):
            async def write_stream(self, chunk):
                await super().write_stream(chunk)
                if not getattr(self, "sent", False):
                    self.sent = True
                    turns.send(message_from("ann", "by the way"))

        async with queued_turns(
            tmp_path, ["the first reply", "the second reply"], store=store
        ) as turns:
            turns.agent.output_router.add_secondary(Interrupting())
            turns.send("hello")
            await turns.settle()
            assert turns.llm.call_count == 2
            rows = [
                (row["type"], row["content"])
                for row in store.get_events("queued")
                if row["type"] in ("text_chunk", "inbound_message")
            ]
            assert rows == [
                ("text_chunk", "the first reply"),
                ("inbound_message", "[direct from ann] by the way"),
                ("text_chunk", "the second reply"),
            ]

    async def test_user_messages_are_not_recorded_a_second_time(self, tmp_path, store):
        async with queued_turns(tmp_path, ["hi"], store=store) as turns:
            turns.send("hello")
            await turns.settle()
            assert inbound_of(store) == []
            assert rebuilt(store) == [("user", "hello"), ("assistant", "hi")]


class TestEditAndRegenerate:
    async def test_an_edit_of_a_later_turn_keeps_the_task(self, tmp_path, store):
        async with queued_turns(tmp_path, ["found", "v1", "v2"], store=store) as turns:
            deliver(turns, LONG_TASK)
            await turns.settle()
            turns.send("explain")
            await turns.settle()
            assert await turns.agent.edit_and_rerun(-1, "explain shorter", turn_index=1)
            await turns.settle()
            asked = user_contents(turns.llm.call_log[-1])
            assert asked == [TASK_AS_READ, "explain shorter"]
            assert [t for role, t in rebuilt(store) if role == "user"] == asked

    async def test_a_message_that_came_later_in_a_turn_does_not_block_its_edit(
        self, tmp_path, store
    ):
        async with queued_turns(tmp_path, ["a", "b", "c"], store=store) as turns:
            turns.send("first")
            await turns.settle()
            deliver(turns, "by the way")
            await turns.settle()
            assert await turns.agent.edit_and_rerun(-1, "changed", turn_index=1)
            await turns.settle()
            assert user_contents(turns.llm.call_log[-1]) == ["changed"]

    async def test_user_positions_do_not_count_messages_of_others(
        self, tmp_path, store
    ):
        async with queued_turns(tmp_path, ["a", "b", "c"], store=store) as turns:
            deliver(turns, LONG_TASK)
            await turns.settle()
            turns.send("mine")
            await turns.settle()
            assert await turns.agent.edit_and_rerun(-1, "changed", user_position=0)
            await turns.settle()
            assert user_contents(turns.llm.call_log[-1]) == [TASK_AS_READ, "changed"]

    async def test_a_new_answer_to_a_message_keeps_it_in_the_log(self, tmp_path, store):
        async with queued_turns(tmp_path, ["a", "b", "again"], store=store) as turns:
            turns.send("first")
            await turns.settle()
            deliver(turns, LONG_TASK)
            await turns.settle()
            await turns.agent.regenerate_last_response()
            await turns.settle()
            assert user_contents(turns.llm.call_log[-1]) == ["first", TASK_AS_READ]
            texts = rebuilt(store)
            assert texts.count(("user", TASK_AS_READ)) == 1
            assert texts[-1] == ("assistant", "again")

    async def test_a_new_answer_keeps_the_slips_of_the_whole_turn(
        self, tmp_path, store
    ):
        async with queued_turns(tmp_path, ["a", "b", "again"], store=store) as turns:
            turns.agent.add_slip("with the question", source="t", key="one")
            turns.send("first")
            await turns.settle()
            turns.agent.add_slip("with the task", source="t", key="two")
            deliver(turns, LONG_TASK)
            await turns.settle()
            await turns.agent.regenerate_last_response()
            await turns.settle()
            messages = replay_conversation(
                store.get_events("queued"), include_metadata=True
            )
            placed = {
                m["content"]: [s.text for s in placed_slips(m["metadata"])]
                for m in messages
                if m["role"] == "user"
            }
            assert placed == {
                "first": ["with the question"],
                TASK_AS_READ: ["with the task"],
            }

    async def test_a_new_answer_to_the_first_task_keeps_it(self, tmp_path, store):
        async with queued_turns(tmp_path, ["a", "again"], store=store) as turns:
            deliver(turns, LONG_TASK)
            await turns.settle()
            await turns.agent.regenerate_last_response()
            await turns.settle()
            assert user_contents(turns.llm.call_log[-1]) == [TASK_AS_READ]
            texts = rebuilt(store)
            assert texts.count(("user", TASK_AS_READ)) == 1
            assert (texts[0][0], texts[-1]) == ("user", ("assistant", "again"))


class TestInboundKind:
    def test_results_of_own_jobs_and_user_messages_are_not_inbound(self):
        assert not is_inbound(create_user_input_event("hi"))
        assert not is_inbound(create_tool_complete_event("bash_1", "done"))
        assert is_inbound(message_from("ann", "one"))

    def test_a_message_the_user_wrote_in_stays_a_user_message(self):
        mixed = [message_from("ann", "one"), create_user_input_event("hi")]
        assert inbound_metadata(mixed) == {}
        assert inbound_metadata([create_tool_complete_event("bash_1", "done")]) == {}
        alone = SimpleNamespace(role="user", metadata=inbound_metadata(mixed[:1]))
        assert not is_user_turn_message(alone)
