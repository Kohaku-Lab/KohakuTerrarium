"""Unit tests for :mod:`kohakuterrarium.core.agent.turn.requests`.

What the model is told about several messages, about one that joins running
work, and about requests "Send now" cut off; and that a rebuilt conversation
says the same.
"""

import asyncio

import pytest

from kohakuterrarium.core.agent.turn.requests import (
    CutOff,
    attach_request_slips,
    cut_off_slip,
    quote_request,
)
from kohakuterrarium.core.controller.context import event_slips
from kohakuterrarium.core.conversation.slips import (
    CUT_OFF_HEAD,
    SEPARATE_SLIP,
    WORKING_SLIP,
    render_slips,
    without_slip_text,
)
from kohakuterrarium.core.events import (
    TriggerEvent,
    create_tool_complete_event,
    create_user_input_event,
)
from kohakuterrarium.llm.media.artifacts import resolve_message_image_urls
from kohakuterrarium.llm.message import (
    ImagePart,
    TextPart,
    join_user_contents,
    normalize_content_parts,
)
from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptEntry
from tests.helpers.creatures.queued_turns import (
    CALL_GATE,
    queued_turns,
    typed_contents,
    user_contents,
)
from tests.helpers.waiting import wait_until

FIRST = f"{WORKING_SLIP}\n{SEPARATE_SLIP}\n[Message 1]"
TWO = f"{SEPARATE_SLIP}\n[Message 1]\n\n{{}}\n\n[Message 2]\n\n{{}}"

INJECTED = "user_input_injected"

SLOW = ScriptEntry("Working on it.", chunk_size=2, delay_per_chunk=0.5)


def folded_slips(entries):
    events = [event for event, _ in entries]
    recorded = [event for event in events if event.type == "user_input"]
    attach_request_slips(events, recorded, working=True)
    contents = [normalize_content_parts(content) for _, content in entries]
    return event_slips(events, join_user_contents(contents)[1])


def folded_view(entries):
    contents = [normalize_content_parts(content) for _, content in entries]
    return render_slips(join_user_contents(contents)[0], folded_slips(entries))


@pytest.fixture
def store(tmp_path):
    opened = SessionStore(tmp_path / "requests.kohakutr")
    opened.init_meta(
        session_id="requests",
        config_type="agent",
        config_path="",
        pwd=str(tmp_path),
        agents=["queued"],
    )
    yield opened
    opened.close()


def rebuilt(store):
    """What the model reads of the user's side in a conversation made from the log."""
    messages = replay_conversation(store.get_events("queued"), include_metadata=True)
    messages = resolve_message_image_urls(messages, session_path=store.path)
    return [
        render_slips(m["content"], m["metadata"].get("slips"))
        for m in messages
        if m["role"] == "user"
    ]


async def begin(turns, *events):
    """Send ``events`` and wait until the model works on them."""
    calls = turns.llm.call_count
    turns.send(*events)
    await wait_until(lambda: turns.llm.call_count == calls + 1, timeout=10)


def last_seen(turns):
    return user_contents(turns.llm.call_log[-1])


class TestFoldedMessageNotes:
    def test_working_note_goes_before_the_first_user_message(self):
        entries = [
            (
                create_tool_complete_event(job_id="bash_1", content="early"),
                "[Tool bash_1 completed]\nearly",
            ),
            (create_user_input_event("TASK B"), "TASK B"),
            (
                create_tool_complete_event(job_id="bash_2", content="late"),
                "[Tool bash_2 completed]\nlate",
            ),
        ]
        assert folded_view(entries) == (
            "[Tool bash_1 completed]\nearly\n\n"
            + WORKING_SLIP
            + "\n\nTASK B\n\n[Tool bash_2 completed]\nlate"
        )

    def test_several_messages_are_numbered_behind_one_note(self):
        entries = [
            (create_user_input_event("TASK B"), "TASK B"),
            (create_user_input_event("TASK C"), "TASK C"),
        ]
        assert folded_view(entries) == f"{FIRST}\n\nTASK B\n\n[Message 2]\n\nTASK C"

    def test_blank_messages_get_no_slip(self):
        entries = [
            (create_user_input_event("   "), "   "),
            (
                create_tool_complete_event(job_id="bash_1", content="out"),
                "[Tool bash_1 completed]\nout",
            ),
        ]
        assert folded_slips(entries) == []

    def test_note_goes_after_leading_non_user_entries(self):
        entries = [
            (create_user_input_event("   "), "   "),
            (create_user_input_event("TASK B"), "TASK B"),
        ]
        content, _ = join_user_contents(
            [normalize_content_parts(content) for _, content in entries]
        )
        (slip,) = folded_slips(entries)
        assert slip[:2] == [content.index("TASK B"), WORKING_SLIP + "\n\n"]
        assert folded_view(entries).endswith(WORKING_SLIP + "\n\nTASK B")

    def test_no_note_without_a_user_message(self):
        entries = [
            (
                create_tool_complete_event(job_id="bash_1", content="one"),
                "[Tool bash_1 completed]\none",
            ),
            (
                TriggerEvent(
                    type="timer", content="", prompt_override="Check the build."
                ),
                "Check the build.",
            ),
        ]
        assert folded_slips(entries) == []

    def test_list_and_text_folds_render_the_same_note_spacing(self):
        tool = create_tool_complete_event(job_id="bash_1", content="early")
        user = create_user_input_event("TASK B")
        text_entries = [(tool, "[Tool bash_1 completed]\nearly"), (user, "TASK B")]
        assert folded_view(text_entries) == (
            "[Tool bash_1 completed]\nearly\n\n" + WORKING_SLIP + "\n\nTASK B"
        )
        parts_entries = [
            (tool, [{"type": "text", "text": "[Tool bash_1 completed]\nearly"}]),
            (user, [{"type": "text", "text": "TASK B"}]),
        ]
        view = folded_view(parts_entries)
        assert view == [
            {"type": "text", "text": "[Tool bash_1 completed]\nearly"},
            {"type": "text", "text": "\n\n"},
            {"type": "text", "text": WORKING_SLIP + "\n\n"},
            {"type": "text", "text": "TASK B"},
        ]
        assert "".join(part.get("text", "") for part in view) == (
            "[Tool bash_1 completed]\nearly\n\n" + WORKING_SLIP + "\n\nTASK B"
        )

    def test_a_parts_message_gets_the_note_as_its_first_part(self):
        image = ImagePart(url="https://x/a.png")
        entries = [
            (create_user_input_event([image]), [image]),
            (create_user_input_event("TASK C"), "TASK C"),
        ]
        view = folded_view(entries)
        assert view[0] == {"type": "text", "text": FIRST + "\n\n"}
        assert view[1] == image.to_dict()
        assert [part["text"] for part in view[2:]] == [
            "\n\n",
            "[Message 2]\n\n",
            "TASK C",
        ]


def without_results(contents):
    """``contents`` without the tool results, which are messages of their own."""
    return [content for content in contents if "TASK" in repr(content)]


class TestTexts:
    def test_a_request_is_quoted_on_one_line_and_cut(self):
        assert quote_request("fix\n\n the  login") == "fix the login"
        assert quote_request("x" * 500) == "x" * 199 + "…"
        image = ImagePart(url="data:image/png;base64," + "A" * 4000)
        assert quote_request([image]).startswith("[image]")

    def test_unknown_requests_are_not_quoted(self):
        assert '"' not in cut_off_slip([])
        assert cut_off_slip([]).startswith(f"{CUT_OFF_HEAD}. ")

    def test_a_summary_does_not_repeat_the_notes(self):
        events = [create_user_input_event(text) for text in ("B", "C")]
        cut = CutOff(None, ['say "[hi]"', "A"])
        slips = attach_request_slips(events, events, working=True, cut_off=cut)
        text = "\n\n".join(["Goal", *(slip.text for slip in slips), "Next"])
        assert without_slip_text(text).split() == ["Goal", "Next"]


class TestMessagesThatOpenATurn:
    async def test_messages_that_waited_for_a_stop_are_numbered(self, tmp_path, store):
        async with queued_turns(tmp_path, [SLOW, "done"], store=store) as turns:
            await begin(turns, "TASK A")
            turns.send("TASK B", "TASK C")
            await wait_until(lambda: len(turns.agent._event_inbox) == 2)
            turns.agent.interrupt()
            await turns.settle()
            assert last_seen(turns)[-1] == TWO.format("TASK B", "TASK C")
            assert typed_contents(turns.agent)[-1] == "TASK B\n\nTASK C"
            assert "\n\n".join(rebuilt(store)[-2:]) == last_seen(turns)[-1]

    async def test_a_new_answer_reads_the_same_text(self, tmp_path, store):
        script = [SLOW, "done", "again"]
        async with queued_turns(tmp_path, script, store=store) as turns:
            await begin(turns, "TASK A")
            turns.send("TASK B", "TASK C")
            await wait_until(lambda: len(turns.agent._event_inbox) == 2)
            turns.agent.interrupt(send_now=True)
            await turns.settle()
            before = last_seen(turns)
            assert before[-1].startswith(f'{CUT_OFF_HEAD}:\n- "TASK A"\n')
            await turns.agent.regenerate_last_response()
            await turns.settle()
            assert last_seen(turns) == before
            assert "\n\n".join(rebuilt(store)) == "\n\n".join(before)

    async def test_others_are_not_counted(self, tmp_path, store):
        timer = TriggerEvent(type="timer", prompt_override="Check the build.")
        async with queued_turns(tmp_path, [SLOW, "done"], store=store) as turns:
            await begin(turns, "TASK A")
            turns.send(timer, "TASK B")
            await wait_until(lambda: len(turns.agent._event_inbox) == 2)
            turns.agent.interrupt()
            await turns.settle()
            assert last_seen(turns)[-1] == "Check the build.\n\nTASK B"
            assert not [e for e in store.get_events("queued") if e["type"] == "slip"]

    async def test_one_message_stays_as_it_is(self, tmp_path, store):
        async with queued_turns(tmp_path, ["done"], store=store) as turns:
            turns.send("TASK A")
            await turns.settle()
            assert last_seen(turns) == ["TASK A"]
            assert not [e for e in store.get_events("queued") if e["type"] == "slip"]


class TestMessagesThatJoin:
    async def test_the_log_gives_each_message_its_own_note(self, tmp_path, store):
        image = ImagePart(url="data:image/png;base64,AAAA")
        script = [CALL_GATE, CALL_GATE, "done", "again"]
        async with queued_turns(tmp_path, script, store=store) as turns:
            await turns.start("TASK A")
            turns.send("TASK B", "TASK C")
            await wait_until(lambda: turns.llm.call_count == 2, timeout=10)
            turns.send([TextPart(text="TASK D"), image], "TASK E")
            turns.gate.release.set()
            await turns.settle()
            seen = without_results(last_seen(turns))
            assert len(seen) == 3
            placed = seen[2].pop(2)
            assert placed["text"].startswith("Attached picture: ")
            assert [part.get("text") for part in seen[2]] == [
                f"{FIRST}\n\n",
                "TASK D",
                None,
                "\n\n",
                "[Message 2]\n\n",
                "TASK E",
            ]
            assert rebuilt(store) == seen
            await turns.agent.regenerate_last_response()
            await turns.settle()
            again = without_results(last_seen(turns))
            assert again[2].pop(2) == placed
            assert again == seen
            assert rebuilt(store) == seen

    async def test_a_result_written_meanwhile_does_not_part_them(self, tmp_path, store):
        channel = TriggerEvent(type="channel_message", content="TASK D from a peer")
        script = [CALL_GATE, "done", "late"]
        async with queued_turns(tmp_path, script, store=store) as turns:
            await turns.start("TASK A")
            write = store.run

            def logged(kind):
                return [e for e in store.get_events("queued") if e["type"] == kind]

            async def let_the_tool_end(fn, *args, **kwargs):
                written = await write(fn, *args, **kwargs)
                if logged(INJECTED) and not turns.gate.release.is_set():
                    turns.gate.release.set()
                    await wait_until(lambda: logged("tool_result"), timeout=10)
                return written

            store.run = let_the_tool_end
            turns.send("TASK B", "TASK C", channel, "TASK E")
            await turns.settle()
            seen = without_results(last_seen(turns))
            assert len(seen) == 2
            assert without_results(rebuilt(store)) == seen
            assert logged("inbound_message")[0]["content"] in seen[1]
            assert [(e["content"], e["turn_index"]) for e in logged(INJECTED)] == [
                ("TASK B", 1),
                ("TASK C", 1),
                ("TASK E", 1),
            ]


class TestSendNow:
    async def _cut(self, turns, *messages, send_now=True):
        """Queue ``messages`` behind the running turn and let them pass."""
        turns.send(*messages)
        await wait_until(lambda: len(turns.agent._event_inbox) == len(messages))
        turns.agent.interrupt(send_now=send_now)

    async def test_the_model_is_told_what_was_cut_off(self, tmp_path, store):
        async with queued_turns(tmp_path, [SLOW, "b", "c"], store=store) as turns:
            await begin(turns, "TASK A")
            await self._cut(turns, "TASK B")
            await turns.settle()
            note = cut_off_slip(["TASK A"])
            assert last_seen(turns)[-1] == f"{note}\n\nTASK B"
            assert rebuilt(store)[-1] == f"{note}\n\nTASK B"
            assert typed_contents(turns.agent)[-1] == "TASK B"
            typed = [e for e in store.get_events("queued") if e["type"] != "slip"]
            assert CUT_OFF_HEAD not in repr(typed)
            turns.send("TASK C")
            await turns.settle()
            assert last_seen(turns)[-1] == "TASK C"

    async def test_one_message_goes_alone_and_the_rest_keeps_its_order(self, tmp_path):
        async with queued_turns(tmp_path, [SLOW, "c", "b and d"]) as turns:
            agent = turns.agent
            await begin(turns, "TASK A")
            for name in "BCD":
                turns.background(agent.inject_input(f"TASK {name}", pending_id=name))
            await wait_until(lambda: len(agent._event_inbox) == 3)
            agent.interrupt(send_now="C")
            await turns.settle()
            assert [seen[-1] for seen in map(user_contents, turns.llm.call_log)] == [
                "TASK A",
                f'{cut_off_slip(["TASK A"])}\n\nTASK C',
                TWO.format("TASK B", "TASK D"),
            ]

    async def test_a_message_sent_now_may_come_after_the_wish(self, tmp_path):
        """A client asks for both at once, and either may arrive first."""
        async with queued_turns(tmp_path, [SLOW, "c", "b"]) as turns:
            agent = turns.agent
            await begin(turns, "TASK A")
            turns.background(agent.inject_input("TASK B", pending_id="B"))
            await wait_until(lambda: len(agent._event_inbox) == 1)
            assert not agent.interrupt(send_now="C")
            turns.background(agent.inject_input("TASK C", pending_id="C"))
            await turns.settle()
            assert [seen[-1] for seen in map(user_contents, turns.llm.call_log)] == [
                "TASK A",
                f'{cut_off_slip(["TASK A"])}\n\nTASK C',
                "TASK B",
            ]

    async def test_the_answer_to_a_message_is_not_cut_off_by_sending_it(self, tmp_path):
        """The click may come when the turn has just taken the message."""
        async with queued_turns(tmp_path, [SLOW]) as turns:
            turns.background(turns.agent.inject_input("TASK A", pending_id="A"))
            await wait_until(lambda: turns.llm.call_count == 1, timeout=10)
            await asyncio.wait_for(
                turns.agent.interrupt_and_wait(send_now="A"), timeout=0.2
            )
            await turns.settle()
            assert turns.agent.controller.conversation.get_messages()[-1].content == (
                "Working on it."
            )

    async def test_a_plain_stop_says_nothing(self, tmp_path):
        async with queued_turns(tmp_path, [SLOW, "b"]) as turns:
            await begin(turns, "TASK A")
            await self._cut(turns, "TASK B", send_now=False)
            await turns.settle()
            assert last_seen(turns)[-1] == "TASK B"

    async def test_requests_cut_off_one_after_another_are_all_named(self, tmp_path):
        async with queued_turns(tmp_path, [SLOW, SLOW, "c", "d"]) as turns:
            await begin(turns, "TASK A")
            await self._cut(turns, "TASK B")
            await wait_until(lambda: turns.llm.call_count == 2, timeout=10)
            await self._cut(turns, "TASK C")
            await turns.settle()
            note = cut_off_slip(["TASK A", "TASK B"])
            assert last_seen(turns)[-1] == f"{note}\n\nTASK C"

    async def test_a_stop_drops_what_was_owed(self, tmp_path):
        async with queued_turns(tmp_path, [SLOW, SLOW, "c", "d"]) as turns:
            await begin(turns, "TASK A")
            await self._cut(turns, "TASK B")
            await wait_until(lambda: turns.llm.call_count == 2, timeout=10)
            await self._cut(turns, "TASK C", send_now=False)
            await turns.settle()
            assert last_seen(turns)[-1] == "TASK C"

    async def test_the_note_waits_for_a_message_of_the_user(self, tmp_path):
        timer = TriggerEvent(type="timer", prompt_override="Check the build.")
        async with queued_turns(tmp_path, [SLOW, "t", "b"]) as turns:
            await begin(turns, "TASK A")
            await self._cut(turns, timer)
            await turns.settle()
            assert last_seen(turns)[-1] == "Check the build."
            turns.send("TASK B")
            await turns.settle()
            assert last_seen(turns)[-1] == f'{cut_off_slip(["TASK A"])}\n\nTASK B'

    async def test_an_answered_or_replaced_request_is_not_named(self, tmp_path):
        async with queued_turns(tmp_path, ["a", "b", SLOW, "e", "f"]) as turns:
            turns.send("TASK A")
            await turns.settle()
            turns.agent.interrupt(send_now=True)
            turns.send("TASK B")
            await turns.settle()
            assert last_seen(turns)[-1] == "TASK B"
            await begin(turns, "TASK C")
            turns.agent.interrupt(send_now=True)
            await wait_until(lambda: not turns.agent.is_processing)
            assert await turns.agent.edit_and_rerun(-1, "TASK C2", turn_index=3)
            await turns.settle()
            turns.send("TASK D")
            await turns.settle()
            assert last_seen(turns)[-1] == "TASK D"

    async def test_a_new_answer_that_is_cut_off_names_its_question(self, tmp_path):
        async with queued_turns(tmp_path, [SLOW, "b", SLOW, "c"]) as turns:
            await begin(turns, "TASK A")
            await self._cut(turns, "TASK B")
            await turns.settle()
            rerun = turns.background(turns.agent.regenerate_last_response())
            await wait_until(lambda: turns.llm.call_count == 3, timeout=10)
            await self._cut(turns, "TASK C")
            await turns.settle()
            await rerun
            note = cut_off_slip(["TASK A", "TASK B"])
            assert last_seen(turns)[-1] == f"{note}\n\nTASK C"

    async def test_work_nobody_asked_for_by_name_is_not_quoted(self, tmp_path):
        result = create_tool_complete_event(job_id="bash_1", content="one")
        async with queued_turns(tmp_path, [SLOW, "b"]) as turns:
            await begin(turns, result)
            await self._cut(turns, "TASK B")
            await turns.settle()
            assert last_seen(turns)[-1] == f"{cut_off_slip([])}\n\nTASK B"

    async def test_a_message_after_the_answer_is_told_only_its_own_turn(self, tmp_path):
        answer = ScriptEntry("A is finished.", chunk_size=20, delay_per_chunk=0.5)
        async with queued_turns(tmp_path, [answer, SLOW, "c"]) as turns:
            turns.send("TASK A")
            await wait_until(lambda: turns.llm.call_count == 1)
            turns.send("TASK B")
            await wait_until(lambda: turns.llm.call_count == 2, timeout=10)
            await self._cut(turns, "TASK C")
            await turns.settle()
            assert last_seen(turns)[-1] == f'{cut_off_slip(["TASK B"])}\n\nTASK C'
