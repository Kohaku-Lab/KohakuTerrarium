"""What a creature says is in the session, in order, whatever ends or fails."""

import asyncio
import threading

import pytest

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.incoming.inbox import EventEnvelope
from kohakuterrarium.core.incoming.startup_output import StartupOutput
from kohakuterrarium.core.scratchpad import Scratchpad
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.session.history.replay import replay_conversation
from tests.helpers.system.other_process import events_on_disk
from tests.helpers.creatures.recording import agent_at
from tests.helpers.waiting import wait_until

# More than is held in memory before the text is written beside the log.
LONG = "words " * 100


def _fail_on(monkeypatch, store, method, *kinds):
    """Let ``method`` of the store raise, for the given event types or always."""
    real = getattr(store, method)

    def fail(*args, **kwargs):
        if not kinds or args[1] in kinds:
            raise OSError("the file takes nothing")
        return real(*args, **kwargs)

    monkeypatch.setattr(store, method, fail)


async def _texts(log, *fields):
    rows = await log.rows("text_chunk")
    return [tuple(row.get(name) for name in ("content", *fields)) for row in rows]


class TestText:
    async def test_pieces_are_one_row_in_front_of_what_follows(self, record):
        log = record()
        await log.out.emit(OutputEvent(type="processing_start"))
        await log.out.write_stream("Hello, ")
        await log.out.write("world")
        await log.out.emit(OutputEvent(type="text", content="!"))
        assert await _texts(log) == [], "the text is still being written"
        log.tell("tool_start", "[bash] x")
        await log.out.write_stream("")
        log.tell("tool_done", "[bash] ok")
        await log.out.write_stream("after")
        await log.out.emit(OutputEvent(type="processing_end"))
        await log.out.on_processing_start()
        await log.out.write_stream("next")
        await log.out.on_processing_end()
        found = [
            (row["type"], row.get("content"), row.get("chunk_seq"))
            for row in await log.rows()
        ]
        assert found == [
            ("processing_start", None, None),
            ("text_chunk", "Hello, world!", 0),
            ("tool_call", None, None),
            ("tool_result", None, None),
            ("text_chunk", "after", 1),
            ("processing_end", None, None),
            ("processing_start", None, None),
            ("text_chunk", "next", 0),
            ("processing_end", None, None),
        ]

    @pytest.mark.parametrize("boundary", ["flush", "stop"])
    @pytest.mark.parametrize("before", ["", LONG], ids=["short", "long"])
    async def test_an_orderly_end_keeps_the_last_words_once(
        self, record, boundary, before
    ):
        log = record(agent_at(3, 2))
        await getattr(log.out, boundary)()
        assert await log.rows() == [], "nothing said is no row"
        if before:
            await log.out.write_stream(before)
            await log.out.drain()
        await log.out.write_stream("TAIL")
        await getattr(log.out, boundary)()
        await log.out.flush()
        await log.out.stop()
        said = [(before + "TAIL", 3, 2)]
        assert await _texts(log, "turn_index", "branch_id") == said
        log.end()
        assert await _texts(record(), "turn_index", "branch_id") == said

    @pytest.mark.parametrize(
        ("startup", "place"),
        [(False, (2, 1, [[1, 1]])), (True, (None, None, None))],
        ids=["turn", "startup-turn"],
    )
    async def test_a_new_process_files_the_broken_off_text_where_it_was_said(
        self, record, startup, place
    ):
        log = record(agent_at(2, 1, ((1, 1),)))
        if startup:
            await log.out.on_processing_start()
            await log.out.on_processing_end()
            log.agent._startup_output = StartupOutput()
            event = TriggerEvent(type=EventType.STARTUP)
            log.agent._startup_output.begin_turn([EventEnvelope(event)])
        await log.out.on_processing_start()
        await log.out.write_stream(LONG)
        log.end()

        # Nobody starts the output, and the agent is a turn further.
        again = record(agent_at(3))
        fields = ("finalize", "turn_index", "branch_id", "parent_branch_path")
        assert await _texts(again, *fields) == [(LONG, "recovered", *place)]
        await again.out.on_processing_start()
        await again.out.write_stream("fresh")
        await again.out.on_processing_end()
        await again.out.drain()
        again.end()
        said = [(LONG, "recovered"), ("fresh", None)]
        assert await _texts(record(), "finalize") == said

    async def test_the_place_of_broken_off_text_is_found_from_the_end_of_the_log(
        self, record, monkeypatch
    ):
        log = record(agent_at(2))
        await log.out.on_processing_start()
        await log.out.write_stream(LONG)
        log.end()
        with monkeypatch.context() as patched:
            patched.setattr("kohakuterrarium.session.store.SessionStore.get_events", 0)
            again = record(agent_at(3))
        assert await _texts(again, "turn_index") == [(LONG, 2)]

    async def test_the_copy_beside_the_log_goes_with_the_row(self, record, monkeypatch):
        log = record()
        writers = set()
        tables = type(log.store.state)
        write = tables.put_many

        def watch(table, rows):
            if rows[0][0] == "alice:open_text":
                writers.add(threading.get_ident())
            return write(table, rows)

        monkeypatch.setattr(tables, "put_many", watch)
        await log.out.write_stream(LONG)
        await log.out.drain()
        assert log.store.state["alice:open_text"] == LONG
        await log.out.flush()
        assert log.store.state["alice:open_text"] == ""
        await wait_until(lambda: events_on_disk(log.store.path) == 1)
        assert writers == {await log.store.run(threading.get_ident)}

    async def test_text_is_recorded_though_its_copy_could_not_be_written(
        self, record, monkeypatch
    ):
        log = record()

        def fail(table, rows):
            raise OSError("the file takes nothing")

        with monkeypatch.context() as patched:
            patched.setattr(type(log.store.state), "put_many", fail)
            await log.out.write_stream(LONG)
            await log.out.drain()
        await log.out.write_stream("end")
        await log.out.flush()
        assert await _texts(log) == [(LONG + "end",)]


class TestAssistantRounds:
    MESSAGE = {"message": {"role": "assistant", "content": "final"}}

    @pytest.mark.parametrize("lost", [False, True], ids=["written", "message-lost"])
    async def test_the_streamed_copy_goes_only_when_the_whole_message_is_written(
        self, record, monkeypatch, lost
    ):
        log = record(agent_at())
        kinds = ("text_chunk", "assistant_message") if lost else ("text_chunk",)
        with monkeypatch.context() as patched:
            _fail_on(patched, log.store, "append_event", *kinds)
            await log.out.emit(OutputEvent(type="assistant_round_start"))
            await log.out.emit(OutputEvent(type="text", content=LONG))
            await log.out.emit(
                OutputEvent(type="assistant_message", payload=self.MESSAGE)
            )
            await log.out.drain()
        log.end()
        messages = replay_conversation(await record(agent_at()).rows())
        assert [m["content"] for m in messages] == [LONG if lost else "final"]

    @pytest.mark.parametrize("captured", [True, False])
    async def test_a_message_is_recorded_as_it_was_where_its_round_began(
        self, record, captured
    ):
        log = record(
            agent_at(2, 3, ((1, 2),)),
            capture_activity=captured,
            event_key_prefix="host:alice",
        )
        text = {"type": "text", "text": "final"}
        call = {"id": "c1", "function": {"name": "echo", "arguments": "{}"}}
        message = {
            "role": "assistant",
            "content": [text],
            "tool_calls": [call],
            "provider_state": {"key": ["value"]},
        }
        await log.out.emit(OutputEvent(type="assistant_round_start"))
        await log.out.emit(OutputEvent(type="text", content="streamed"))
        await log.out.emit(
            OutputEvent(type="assistant_message", payload={"message": message})
        )
        text["text"] = "changed"
        message["provider_state"]["key"].append("changed")
        log.agent._branch_id = 9
        start, streamed, whole = await log.rows()
        assert start["type"] == "assistant_round_start"
        assert streamed["type"] == "text_chunk"
        assert whole["type"] == "assistant_message"
        assert whole["round_start_event_id"] == start["event_id"]
        assert whole["message"] == {
            "role": "assistant",
            "content": [{"type": "text", "text": "final"}],
            "tool_calls": [call],
            "provider_state": {"key": ["value"]},
        }
        place = (whole["turn_index"], whole["branch_id"], whole["parent_branch_path"])
        assert place == (2, 3, [[1, 2]])


class TestLiveTail:
    @pytest.mark.parametrize("captured", [True, False])
    async def test_every_output_moves_the_position_on(self, record, captured):
        log = record(capture_activity=captured)
        out = log.out
        seen = [out.position]
        for step in (
            lambda: out.write_stream("text"),
            lambda: out.emit(OutputEvent(type="custom", content="x")),
            lambda: out.emit(OutputEvent(type="user_input", content="hi")),
            lambda: out.emit(OutputEvent(type="workspace_moved")),
            out.on_processing_end,
        ):
            await step()
            seen.append(out.position)
        out.on_activity("tool_start", "[bash] ls")
        seen.append(out.position)
        log.tell("tool_done", "[bash] ok")
        seen.append(out.position)
        assert seen == sorted(set(seen))
        await out.write_stream("")
        assert out.position == seen[-1]
        log.end()
        after = record()
        await after.out.write_stream("b")
        assert after.out.position > out.position

    async def test_holds_only_the_text_no_event_has_yet(self, record):
        log = record(agent_at(3, 2))
        await log.out.write_stream("so ")
        await log.out.write_stream("far")
        assert log.out.live_tail() == {
            "position": log.out.position,
            "text": "so far",
            "turn_index": 3,
            "branch_id": 2,
        }
        await log.out.on_processing_end()
        assert log.out.live_tail()["text"] == ""


@pytest.mark.parametrize(
    ("agent", "place"),
    [
        (None, (None, None, None)),
        (agent_at(5, 2, ((1, 1), (2, 1))), (5, 2, [[1, 1], [2, 1]])),
        (agent_at(5, 2, path=None), (5, 2, None)),
        (agent_at(0, 0), (None, None, [])),
    ],
    ids=["nobody", "turn", "no-path", "before-the-first-turn"],
)
async def test_a_row_says_the_place_of_the_agent(record, agent, place):
    log = record(agent)
    log.tell("tool_start")
    [row] = await log.rows()
    names = ("turn_index", "branch_id", "parent_branch_path")
    assert tuple(row.get(name) for name in names) == place


@pytest.mark.parametrize(
    "picture",
    [
        {"url": "u"},
        {
            "url": "u",
            "detail": "high",
            "source_type": "gen",
            "source_name": "dall-e",
            "revised_prompt": "r",
        },
    ],
    ids=["plain", "generated"],
)
async def test_a_picture_is_recorded_with_what_is_known_of_it(record, picture):
    log = record()
    await log.out.emit(OutputEvent(type="assistant_image", payload=picture))
    [row] = await log.rows("assistant_image")
    names = ("url", "detail", "source_type", "source_name", "revised_prompt")
    assert {k: row[k] for k in names if k in row} == {"detail": "auto", **picture}


@pytest.mark.parametrize(
    "kind",
    [
        "user_input",
        "resume_batch",
        "model_recovery",
        "tool_args_progress",
        "workspace_moved",
    ],
)
async def test_what_others_record_or_only_watchers_need_is_no_row(record, kind):
    log = record()
    await log.out.emit(OutputEvent(type=kind, content="x"))
    assert await log.rows() == []


def _talking_agent(turn=2, branch=1):
    """An agent with a conversation of one message and an entry in its scratchpad."""
    conversation = Conversation()
    conversation.append("user", "from the controller", metadata={"turn_index": 2})
    pad = Scratchpad()
    pad.set("k", "v")
    return agent_at(
        turn,
        branch,
        controller=type("Controller", (), {"conversation": conversation}),
        session=type("Session", (), {"scratchpad": pad}),
    )


class TestEndOfATurn:
    @pytest.mark.parametrize(
        ("agent", "expected"),
        [
            (_talking_agent(), ("from the controller", {"turn_index": 2})),
            (None, ("U1", {"event_id": 1, "turn_index": 1, "branch_id": 1})),
        ],
        ids=["conversation", "nobody-to-ask"],
    )
    async def test_the_conversation_is_saved_with_the_turns_of_its_messages(
        self, record, agent, expected
    ):
        log = record(agent)
        place = {"turn_index": 1, "branch_id": 1}
        log.store.append_event("alice", "user_message", {"content": "U1"}, **place)
        await log.out.on_processing_end()
        [message] = log.store.load_conversation("alice")
        assert (message["content"], message["metadata"]) == expected

    @pytest.mark.parametrize(
        ("turn", "branch", "tagged"),
        [(3, 2, (3, 2)), (2, None, None), (0, 1, None), (None, None, None)],
    )
    async def test_the_saved_conversation_names_its_branch_or_none(
        self, record, turn, branch, tagged
    ):
        log = record(agent_at(2, 1))
        await log.out.on_processing_end()
        assert log.store.state["alice:snapshot_branch"]["branch_id"] == 1
        log.agent._turn_index, log.agent._branch_id = turn, branch
        await log.out.on_processing_end()
        tag = log.store.state.get("alice:snapshot_branch")
        assert (tag and (tag["turn_index"], tag["branch_id"])) == tagged

    @pytest.mark.parametrize(
        "failing", ["append_event", "save_branch_snapshot", "save_state", "flush"]
    )
    async def test_what_cannot_be_saved_takes_nothing_else_along(
        self, record, monkeypatch, failing
    ):
        method = "flush_or_hold" if failing == "flush" else failing
        log = record(_talking_agent())
        with monkeypatch.context() as patched:
            _fail_on(patched, log.store, method)
            log.store.meta["last_active"] = "2020-01-01T00:00:00+00:00"
            await log.out.on_processing_start()
            await log.out.write_stream("said")
            await log.out.on_processing_end()
        saved = {
            "append_event": await _texts(log) == [("said",)],
            "save_branch_snapshot": bool(log.store.load_conversation("alice")),
            "save_state": log.store.load_scratchpad("alice") == {"k": "v"},
            "flush": True,
        }
        others = {name: kept for name, kept in saved.items() if name != failing}
        assert all(others.values()), others
        # The list of saved sessions puts the one used last on top.
        assert log.store.load_meta()["last_active"] > "2021"


async def test_rows_wait_in_order_for_a_busy_file_and_outlast_a_cancelled_turn(
    record, monkeypatch
):
    log = record()
    entered, release = asyncio.Event(), threading.Event()
    loop, append = asyncio.get_running_loop(), log.store.append_event

    def busy(*args, **kwargs):
        loop.call_soon_threadsafe(entered.set)
        assert release.wait(10), "a report blocked the loop"
        return append(*args, **kwargs)

    monkeypatch.setattr(log.store, "append_event", busy)
    try:
        for i in range(12):
            log.tell("tool_done", f"[bash] r{i}", job_id=f"j{i}")
        await asyncio.wait_for(entered.wait(), 10)
        turn = asyncio.create_task(log.out.drain())
        await asyncio.sleep(0)
        turn.cancel()
        with pytest.raises(asyncio.CancelledError):
            await turn
        later = asyncio.create_task(log.out.drain())
        await asyncio.sleep(0)
        assert not later.done(), "the rows are not written yet"
        release.set()
        await asyncio.wait_for(later, 10)
        rows = await log.rows()
        assert [row["call_id"] for row in rows] == [f"j{i}" for i in range(12)]
    finally:
        release.set()


class TestScratchpad:
    async def test_the_latest_state_is_saved_without_a_write_for_each_change(
        self, record, monkeypatch
    ):
        log = record(_talking_agent())
        pad = log.agent.session.scratchpad
        entered, release = threading.Event(), threading.Event()
        written, save = [], log.store.save_state

        def slow_save(name, **kwargs):
            written.append(kwargs["scratchpad"]["k"])
            entered.set()
            assert release.wait(10)
            save(name, **kwargs)

        monkeypatch.setattr(log.store, "save_state", slow_save)
        try:
            log.out.save_scratchpad()
            assert await asyncio.to_thread(entered.wait, 10)
            for i in range(6):
                pad.set("k", str(i))
                log.out.save_scratchpad()
        finally:
            release.set()
        await log.out.drain()
        assert written == ["v", "5"]
        assert log.store.load_scratchpad("alice") == {"k": "5"}
        pad.set("k", "after")
        log.out.save_scratchpad()
        await log.out.drain()
        assert log.store.load_scratchpad("alice") == {"k": "after"}

    async def test_a_change_while_a_turn_is_saved_is_not_overwritten(
        self, record, monkeypatch
    ):
        log = record(_talking_agent())
        entered, release = threading.Event(), threading.Event()
        save = log.store.save_branch_snapshot

        def slow_save(*args, **kwargs):
            entered.set()
            assert release.wait(10)
            save(*args, **kwargs)

        monkeypatch.setattr(log.store, "save_branch_snapshot", slow_save)
        ending = asyncio.create_task(log.out.on_processing_end())
        try:
            assert await asyncio.to_thread(entered.wait, 10)
            log.agent.session.scratchpad.set("k", "changed")
            log.out.save_scratchpad()
        finally:
            release.set()
        await ending
        await log.out.drain()
        assert log.store.load_scratchpad("alice") == {"k": "changed"}
