"""Unit tests for :mod:`kohakuterrarium.core.agent.turn.mid_turn`."""

import asyncio

from kohakuterrarium.core.conversation.slips import WORKING_SLIP
from kohakuterrarium.core.events import TriggerEvent, create_tool_complete_event
from kohakuterrarium.llm.message import FilePart, ImagePart, TextPart
from kohakuterrarium.core.agent.turn.mid_turn import AgentMidTurnMixin
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptEntry
from tests.helpers.creatures.queued_turns import (
    CALL_GATE,
    queued_turns,
    typed_contents,
    user_contents,
)
from tests.helpers.waiting import wait_until

_IMAGE_URL = "data:image/png;base64," + "A" * 4000


def _resolve(event):
    return AgentMidTurnMixin._resolve_injected_content(object(), event)


class TestResolveInjectedContent:
    def test_prompt_event_with_media_keeps_the_image_part(self):
        event = TriggerEvent(
            type="channel_message",
            content=[ImagePart(url=_IMAGE_URL)],
            prompt_override="[inbox] carol: look",
        )
        resolved = _resolve(event)
        assert resolved[0]["type"] == "text"
        assert resolved[0]["text"].startswith("[inbox] carol: look")
        assert "AAAA" not in resolved[0]["text"]
        assert [p["image_url"]["url"] for p in resolved[1:]] == [_IMAGE_URL]

    def test_prompt_event_with_text_content_is_the_prompt(self):
        event = TriggerEvent(
            type="channel_message", content="raw", prompt_override="[inbox] carol: raw"
        )
        assert _resolve(event) == "[inbox] carol: raw"


WHILE_WORKING = (
    "[The user sent the following while you were working. Your current tasks still "
    "stand unless the user says otherwise or stops you.]\n\n"
)


FIRST_OF_SEVERAL = WHILE_WORKING.strip() + (
    "\n[The user sent these messages separately. Handle every one of them; where two "
    "conflict, the later one counts.]\n[Message 1]\n\n"
)


async def _folded(tmp_path, *events, store=None, messages=1):
    """What the model and the conversation hold once ``events`` joined a running turn.

    With several ``messages`` it is a list of each.
    """
    async with queued_turns(
        tmp_path, [CALL_GATE, "done", "after"], store=store
    ) as turns:
        await turns.start("TASK A")
        turns.send(*events)
        await wait_until(lambda: turns.llm.call_count == 2, timeout=10)
        seen = user_contents(turns.llm.call_log[1])[1 : messages + 1]
        kept = typed_contents(turns.agent)[1 : messages + 1]
        turns.gate.release.set()
        await wait_until(lambda: turns.llm.call_count == 3, timeout=10)
        await turns.settle()
        return (seen, kept) if messages > 1 else (seen[0], kept[0])


def _without_background_status(text):
    return text.split("\n\n[Still running ", 1)[0]


class TestFoldedMessageNotes:
    async def test_messages_sent_one_by_one_are_numbered_for_the_model(self, tmp_path):
        seen, kept = await _folded(tmp_path, "TASK B", "TASK C")
        assert seen == FIRST_OF_SEVERAL + "TASK B\n\n[Message 2]\n\nTASK C"
        assert kept == "TASK B\n\nTASK C"

    async def test_one_message_says_the_running_task_still_stands(self, tmp_path):
        seen, kept = await _folded(tmp_path, "TASK B")
        assert seen == WHILE_WORKING + "TASK B"
        assert kept == "TASK B"

    async def test_message_after_the_final_answer_is_not_marked_as_while_working(
        self, tmp_path
    ):
        answer = ScriptEntry("A is finished.", chunk_size=20, delay_per_chunk=0.5)
        async with queued_turns(tmp_path, [answer, "next"]) as turns:
            turns.send("TASK A")
            await wait_until(lambda: turns.llm.call_count == 1)
            turns.send("TASK B")
            await turns.settle()
            assert user_contents(turns.llm.call_log[1]) == ["TASK A", "TASK B"]
            assert typed_contents(turns.agent) == ["TASK A", "TASK B"]

    async def test_message_while_the_model_works_again_is_marked(self, tmp_path):
        answer = ScriptEntry("A is finished.", chunk_size=20, delay_per_chunk=0.5)
        script = [answer, CALL_GATE, "done", "after"]
        async with queued_turns(tmp_path, script) as turns:
            turns.send("TASK A")
            await wait_until(lambda: turns.llm.call_count == 1)
            turns.send("TASK B")
            await asyncio.wait_for(turns.gate.started.wait(), 10)
            assert user_contents(turns.llm.call_log[1]) == ["TASK A", "TASK B"]
            assert len(turns.agent._active_event_run) == 2
            turns.send("TASK C")
            await wait_until(lambda: turns.llm.call_count == 3, timeout=10)
            contents = user_contents(turns.llm.call_log[2])
            assert contents[:3] == ["TASK A", "TASK B", WHILE_WORKING + "TASK C"]
            turns.gate.release.set()
            await wait_until(lambda: turns.llm.call_count == 4, timeout=10)
            await turns.settle()

    async def test_other_events_are_neither_counted_nor_taken_for_the_user(
        self, tmp_path
    ):
        seen, kept = await _folded(
            tmp_path,
            create_tool_complete_event(job_id="bash_1", content="first result"),
            "TASK B",
            TriggerEvent(type="timer", content="", prompt_override="Check the build."),
            create_tool_complete_event(job_id="bash_2", content="second result"),
            "TASK C",
            messages=2,
        )
        results = (
            "[Tool bash_1 completed]\nfirst result\n\n"
            "[Tool bash_2 completed]\nsecond result"
        )
        assert _without_background_status(seen[0]) == results
        assert _without_background_status(kept[0]) == results
        assert seen[1] == (
            FIRST_OF_SEVERAL + "TASK B\n\nCheck the build.\n\n[Message 2]\n\nTASK C"
        )
        assert kept[1] == "TASK B\n\nCheck the build.\n\nTASK C"

    async def test_events_without_a_user_message_carry_no_slip(self, tmp_path):
        async with queued_turns(tmp_path, [CALL_GATE, "done", "after"]) as turns:
            await turns.start("TASK A")
            turns.send(
                create_tool_complete_event(job_id="bash_1", content="one"),
                TriggerEvent(
                    type="timer", content="", prompt_override="Check the build."
                ),
            )
            turns.gate.release.set()
            await turns.settle()
            request = next(
                req for req in turns.llm.call_log if len(user_contents(req)) > 1
            )
            seen = user_contents(request)[1:3]
            kept = typed_contents(turns.agent)[1:3]
        assert seen[0].startswith("[Tool bash_1 completed]\none")
        assert kept[1] == seen[1] == "Check the build."
        assert WORKING_SLIP not in seen[0]

    async def test_images_and_files_stay_with_their_message(self, tmp_path):
        image = ImagePart(url=_IMAGE_URL)
        attached = FilePart(name="spec.txt", content="the spec", mime="text/plain")
        seen, kept = await _folded(
            tmp_path, [TextPart(text="TASK B"), image], "TASK C", [attached]
        )
        said = [part.get("text", part["type"]) for part in seen]
        assert said.pop(8).startswith("Attached file: spec.txt\nPath: ")
        assert said == [
            FIRST_OF_SEVERAL,
            "TASK B",
            "image_url",
            "\n\n",
            "[Message 2]\n\n",
            "TASK C",
            "\n\n",
            "[Message 3]\n\n",
            "1\tthe spec",
        ]
        assert [type(part) for part in kept] == [
            TextPart,
            ImagePart,
            TextPart,
            TextPart,
            TextPart,
            FilePart,
        ]

    async def test_text_sent_once_never_changes(self, tmp_path):
        async with queued_turns(
            tmp_path, [CALL_GATE, "done", "after", "more"]
        ) as turns:
            await turns.start("TASK A")
            turns.send("TASK B", "TASK C")
            await wait_until(lambda: turns.llm.call_count == 2, timeout=10)
            second = turns.llm.call_log[1]
            turns.gate.release.set()
            await wait_until(lambda: turns.llm.call_count == 3, timeout=10)
            await turns.settle()
            turns.send("TASK D")
            await turns.settle()
            calls = turns.llm.call_log
            assert len(calls) == 4
            folded = user_contents(second)[1]
            assert folded == FIRST_OF_SEVERAL + "TASK B\n\n[Message 2]\n\nTASK C"
            assert all(user_contents(request)[1] == folded for request in calls[2:])
            assert user_contents(calls[3])[-1] == "TASK D"

    async def test_records_and_activity_keep_what_was_typed(self, tmp_path):
        store = SessionStore(tmp_path / "notes.kohakutr")
        store.init_meta(
            session_id="notes",
            config_type="agent",
            config_path="",
            pwd=str(tmp_path),
            agents=["queued"],
        )
        try:
            seen, _ = await _folded(tmp_path, "TASK B", "TASK C", store=store)
            assert seen.startswith(FIRST_OF_SEVERAL)
            events = store.get_events("queued")
            injected = [
                e["content"] for e in events if e["type"] == "user_input_injected"
            ]
            assert injected == ["TASK B", "TASK C"]
            typed = [e for e in events if e["type"].startswith("user_")]
            assert {e["type"] for e in typed} == {
                "user_input",
                "user_message",
                "user_input_injected",
            }
            assert all(e["source"] for e in typed)
            others = [e for e in events if e["type"] != "slip"]
            assert "while you were working" not in repr(others)
            assert "[Message" not in repr(others)
        finally:
            store.close()

    async def test_a_single_message_reaches_the_model_unchanged(self, tmp_path):
        async with queued_turns(tmp_path, ["hello"]) as turns:
            turns.send("TASK A")
            await turns.settle()
            assert user_contents(turns.llm.call_log[0]) == ["TASK A"]
            assert "The user sent" not in repr(turns.llm.call_log[0])

    async def test_an_interrupt_leaves_the_next_message_without_a_slip(self, tmp_path):
        async with queued_turns(tmp_path, [CALL_GATE, "stopped", "next"]) as turns:
            await turns.start("TASK A")
            turns.send("TASK B")
            turns.agent.interrupt()
            await turns.settle()
            turns.send("TASK C")
            await turns.settle()
            contents = user_contents(turns.llm.call_log[-1])
            assert contents[-1] == "TASK C"
            assert not any("The user" in content for content in contents)
