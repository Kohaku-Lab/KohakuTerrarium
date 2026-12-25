"""``llm/responses/ws.py``: what a socket session sends, and when it sends it again."""

import asyncio
import json
from contextlib import asynccontextmanager

import openai
import pytest
from openai import AsyncOpenAI
from openai.resources.responses.responses import AsyncResponsesConnection
from websockets import serve
from websockets.exceptions import ConnectionClosedError
from websockets.frames import Close

from kohakuterrarium.llm.responses.ws import (
    MIN_OPENAI_FOR_WS,
    ResponsesWSError,
    ResponsesWSSession,
    event_bytes,
)
from tests.helpers.models.response_socket import (
    ASSIST1,
    USER1,
    USER2,
    Ev,
    Session,
    Socket,
    completed,
    said,
)

CALL1 = {"type": "function_call", "call_id": "c1", "name": "t", "arguments": "{}"}
OUT1 = {"type": "function_call_output", "call_id": "c1", "output": "ok"}
BIG = {"role": "user", "content": [{"type": "input_text", "text": "x" * 5000}]}
HISTORY = [USER1, ASSIST1, USER2]
PAID_TOOL = {"type": "image_generation", "request_replay": "forbid"}


def closed(code, side="received"):
    frame = Close(code, "synthetic close")
    received, sent = (frame, None) if side == "received" else (None, frame)
    return ConnectionClosedError(received, sent)


def assert_whole(request, history=HISTORY):
    assert "previous_response_id" not in request
    assert request["input"] == ["PAIRED", *history]


async def after_one_turn(*scripts, sockets=()):
    """A session whose first turn is over, with the scripts of the next ones."""
    first = Socket([completed("r1")], *scripts)
    session = Session(first, *sockets)
    await session.run([USER1])
    session.ws.record_assistant_echo([ASSIST1])
    return session, first


class TestWhatIsSent:
    async def test_only_what_the_server_does_not_have_yet(self):
        thought = {"type": "reasoning", "summary": [], "content": []}
        socket = Socket(
            [said("A"), completed("r1", call_ids=("c1",))],
            [completed("r2")],
            [completed("r3")],
        )
        session = Session(socket)
        events = await session.run([USER1])
        assert [event.type for event in events] == [
            "response.output_text.delta",
            "response.completed",
        ]
        assert socket.sent[0]["type"] == "response.create"
        assert_whole(socket.sent[0], [USER1])
        session.ws.record_assistant_echo([thought, ASSIST1, CALL1])
        history = [USER1, thought, ASSIST1, CALL1, OUT1, USER2]
        await session.run(history)
        assert socket.sent[1]["previous_response_id"] == "r1"
        assert socket.sent[1]["input"] == [OUT1, USER2]
        session.ws.invalidate()
        await session.run([*history, USER2])
        assert_whole(socket.sent[2], [*history, USER2])

    async def test_an_edited_history_goes_out_whole(self):
        socket = Socket([completed("r1")], [completed("r2")])
        session = Session(socket)
        user = {"role": "user", "content": [{"type": "input_text", "text": "hi"}]}
        await session.run([user])
        session.ws.record_assistant_echo([ASSIST1])
        user["content"][0]["text"] = "EDIT"
        await session.run([user, ASSIST1, USER2])
        assert_whole(socket.sent[1], [user, ASSIST1, USER2])


class TestFrameCeiling:
    @pytest.mark.parametrize("sending", [False, True])
    async def test_1009_is_not_submitted_and_the_same_size_is_never_sent_again(
        self, sending
    ):
        first, second = Socket([closed(1009)]), Socket([completed("r1")])
        if sending:
            first.send_exc = closed(1009)
        session = Session(first, second)
        for _ in range(2):
            with pytest.raises(ResponsesWSError) as caught:
                await session.run([BIG])
            failure = caught.value
            assert failure.oversize
            assert not failure.submitted and not failure.mid_stream
        if not sending:
            assert session.ws.max_message_bytes == event_bytes(first.sent[0]) - 1
        assert first.closed and second.send_attempts == 0
        await session.run([USER1])
        assert_whole(second.sent[0], [USER1])

    async def test_a_turn_over_the_set_size_never_counts_as_a_request(self):
        first, second = Socket([completed("r1")]), Socket([completed("r2")])
        session = Session(first, second, max_message_bytes=1000)
        hosted = {"model": "m", "tools": [{"type": "image_generation"}]}
        with pytest.raises(ResponsesWSError) as caught:
            await session.run([BIG], base=hosted)
        assert caught.value.oversize and not caught.value.submitted
        assert first.send_attempts == 0 and not first.closed
        await session.run([USER1])
        assert session.opened == 1
        await session.run([USER1], base=hosted)
        assert session.opened == 2


async def test_turns_over_http_in_a_row_end_the_socket_and_a_good_one_starts_anew():
    session = Session(Socket([completed("r1")]), fallback_after=2)
    session.ws.note_http_fallback()
    await session.run([USER1])
    session.ws.note_http_fallback()
    assert not session.ws.disabled
    session.ws.note_http_fallback()
    assert session.ws.disabled
    never = Session(fallback_after=0)
    for _ in range(10):
        never.ws.note_http_fallback()
    assert not never.ws.disabled


class TestReplay:
    @pytest.mark.parametrize("side", ["sent", "received"])
    @pytest.mark.parametrize(
        ("code", "again"),
        [
            (1002, False),
            (1008, False),
            (1009, False),
            (4001, False),
            (1011, True),
            (1012, True),
        ],
    )
    async def test_the_code_of_a_close_says_if_it_is_sent_again(
        self, side, code, again
    ):
        session = Session(Socket([closed(code, side)]), Socket([completed("new")]))
        if again:
            events = await session.run([USER1])
            assert events[-1].response.id == "new"
        else:
            with pytest.raises(ResponsesWSError, match=str(code)) as caught:
                await session.run([USER1])
            refused_by_server = code == 1009 and side == "received"
            assert caught.value.oversize is refused_by_server
        assert session.opened == (2 if again else 1)

    @pytest.mark.parametrize("sending", [False, True])
    async def test_a_socket_lost_before_an_event_is_replaced_once(self, sending):
        other = Socket([said("C"), completed("r2")], [completed("r3")])
        session, first = await after_one_turn([], sockets=[other])
        if sending:
            first.send_exc = ConnectionError("write interrupted")
        events = await session.run(HISTORY)
        assert [event.type for event in events] == [
            "response.output_text.delta",
            "response.completed",
        ]
        assert session.opened == 2 and first.closed
        assert first.send_attempts == 2
        assert_whole(other.sent[0])
        session.ws.record_assistant_echo([ASSIST1])
        await session.run([*HISTORY, ASSIST1, USER1])
        assert other.sent[1]["previous_response_id"] == "r2"

    @pytest.mark.parametrize("event", [said("partial"), Ev(type="response.created")])
    async def test_a_socket_lost_after_an_event_is_not(self, event):
        session = Session(Socket([event, ConnectionError("socket dropped")]))
        with pytest.raises(ResponsesWSError) as caught:
            await session.run([USER1])
        assert caught.value.mid_stream
        assert session.opened == 1

    @pytest.mark.parametrize("base", [{"tools": [PAID_TOOL]}, {"background": True}])
    async def test_work_the_server_does_by_itself_is_not_asked_twice(self, base):
        session = Session()
        with pytest.raises(ResponsesWSError):
            await session.run([USER1], base={"model": "m", **base})
        assert session.opened == session.sockets[0].send_attempts == 1

    async def test_a_failed_new_connection_still_says_the_turn_may_have_run(self):
        first, opened = Socket([completed("r1")], []), []

        def connect():
            opened.append(1)
            if len(opened) > 1:
                raise ConnectionError("reconnect failed")
            return first

        session = Session()
        session.ws = ResponsesWSSession(connect)
        await session.run([USER1])
        with pytest.raises(ResponsesWSError, match="reconnect failed") as caught:
            await session.run(HISTORY)
        assert caught.value.submitted and not caught.value.mid_stream
        assert first.send_attempts == 2 and first.closed

    async def test_an_answer_the_server_forgot_is_asked_for_once_more(self):
        forgot = Ev(type="error", error=Ev(code="previous_response_not_found"))
        session, socket = await after_one_turn([forgot], [forgot])
        with pytest.raises(ResponsesWSError):
            await session.run(HISTORY)
        assert len(socket.sent) == 3 and session.opened == 1

    @pytest.mark.parametrize(
        ("event", "reason"),
        [
            (Ev(type="error", error=Ev(code="other", message="boom")), "boom"),
            (
                Ev(
                    type="response.failed",
                    response=Ev(error=Ev(message="generation stopped")),
                ),
                "generation stopped",
            ),
            (
                Ev(
                    type="response.incomplete",
                    response=Ev(incomplete_details=Ev(reason="max_output_tokens")),
                ),
                "max_output_tokens",
            ),
        ],
    )
    async def test_an_answer_that_ends_badly_leaves_the_socket_and_no_history(
        self, event, reason
    ):
        session, socket = await after_one_turn([event], [completed("r2")])
        with pytest.raises(ResponsesWSError, match=reason) as caught:
            await session.run(HISTORY)
        assert not caught.value.mid_stream and not caught.value.transport
        assert not socket.closed and not session.ws.busy
        await session.run(HISTORY)
        assert_whole(socket.sent[2])


@pytest.mark.parametrize("cancelled", [True, False])
async def test_a_turn_that_is_given_up_closes_its_socket_and_forgets_it(cancelled):
    script = [asyncio.CancelledError()] if cancelled else [said("partial")]
    other = Socket([completed("r2")])
    session, first = await after_one_turn(script, sockets=[other])
    if cancelled:
        with pytest.raises(asyncio.CancelledError):
            await session.run(HISTORY)
    else:
        stream = session.ws.stream_turn({"model": "m"}, HISTORY, lambda whole: whole)
        await anext(stream)
        assert session.ws.busy
        await stream.aclose()
    assert first.closed and not session.ws.busy
    await session.run(HISTORY)
    assert_whole(other.sent[0])


@pytest.mark.parametrize(
    ("state", "is_closed", "again"),
    [
        ("CLOSING", False, True),
        ("CLOSED", False, True),
        (None, True, True),
        ("OPEN", False, False),
    ],
)
async def test_a_socket_that_ended_between_turns_is_replaced_before_sending(
    state, is_closed, again
):
    other = Socket([completed("r2")])
    session, first = await after_one_turn([completed("r2")], sockets=[other])
    first.state, first.closed = Ev(name=state), is_closed
    await session.run(HISTORY)
    assert session.opened == (2 if again else 1)
    if again:
        assert first.send_attempts == 1
        assert_whole(other.sent[0])
    else:
        assert first.sent[1]["input"] == [USER2]


async def test_an_sdk_too_old_is_told_once_and_ends_the_socket(caplog):
    calls = []

    def connect():
        calls.append(1)
        raise TypeError("connect() got an unexpected keyword argument 'x'")

    session = Session()
    session.ws = ResponsesWSSession(connect, fallback_after=0)
    with pytest.raises(ResponsesWSError) as caught:
        await session.run([USER1])
    assert not caught.value.transport and not caught.value.submitted
    assert calls == [1] and session.ws.disabled
    session.ws.note_http_fallback()
    said_so = f"openai>={MIN_OPENAI_FOR_WS}"
    assert [r.message for r in caplog.records if said_so in r.message] == [
        f"Responses WebSocket mode needs {said_so}; using HTTP for this conversation"
    ]
    assert "disabled for this conversation" not in caplog.text


async def test_a_connection_that_fails_may_work_the_next_time():
    def connect():
        raise ConnectionError("no upgrade")

    session = Session()
    session.ws = ResponsesWSSession(connect)
    with pytest.raises(ResponsesWSError) as caught:
        await session.run([USER1])
    assert caught.value.transport and not session.ws.disabled


class TestWithTheRealSdk:
    async def test_a_large_request_that_fails_tells_why_and_is_not_sent_again(self):
        class Raw:
            attempts, closed = 0, False
            failure = ConnectionError("synthetic underlying send failure")

            async def send(self, data):
                self.attempts += 1
                raise self.failure

            async def recv(self, **_options):
                raise EOFError

            async def close(self, **_options):
                self.closed = True

        class Manager:
            async def enter(self):
                return AsyncResponsesConnection(connection=raw)

        raw, session = Raw(), Session()
        session.ws = ResponsesWSSession(Manager)
        history = [{"role": "user", "content": "x" * (1024**2 + 1)}]
        with pytest.raises(ResponsesWSError, match=str(Raw.failure)) as caught:
            await session.run(history, base={"model": "m", "tools": [PAID_TOOL]})
        assert caught.value.submitted and caught.value.transport
        assert not caught.value.mid_stream
        assert raw.attempts == 1 and raw.closed
        causes, cause = [], caught.value.__cause__
        while cause is not None and cause not in causes:
            causes.append(cause)
            cause = cause.__cause__ or cause.__context__
        assert Raw.failure in causes

    @pytest.mark.parametrize("chain", ["__cause__", "__context__", None])
    async def test_a_full_queue_names_what_filled_it(self, chain):
        below = ConnectionError("synthetic underlying send failure")
        full = openai.WebSocketQueueFullError("synthetic queue overflow")
        if chain is not None:
            setattr(full, chain, below)
        socket = Socket()
        socket.send_exc = full
        session = Session(socket)
        with pytest.raises(ResponsesWSError) as caught:
            await session.run([USER1], base={"model": "m", "tools": [PAID_TOOL]})
        assert str(caught.value) == str(full if chain is None else below)
        assert caught.value.__cause__ is full
        assert caught.value.submitted and caught.value.transport
        assert session.opened == socket.send_attempts == 1 and socket.closed

    async def test_a_socket_the_server_closed_is_replaced_before_sending(self):
        asked, gone = [], asyncio.Event()

        async def respond(socket):
            asked.append(json.loads(await socket.recv()))
            response = {"id": f"r{len(asked)}", "status": "completed", "output": []}
            await socket.send(
                json.dumps({"type": "response.completed", "response": response})
            )
            if len(asked) == 1:
                await socket.close(code=1001)
                gone.set()
            else:
                await socket.wait_closed()

        async with served(respond) as session:
            await session.run([USER1])
            session.ws.record_assistant_echo([ASSIST1])
            await gone.wait()
            events = await session.run(HISTORY)
            assert events[-1].response.id == "r2"
            assert len(asked) == 2
            assert_whole(asked[1])

    async def test_closing_reads_what_the_server_still_sends(self):
        codes, burst_sent = [], asyncio.Event()

        async def respond(socket):
            await socket.recv()
            first = {"type": "response.output_text.delta", "delta": "first"}
            await socket.send(json.dumps(first))
            for _ in range(32):
                await socket.send("discard during close")
            burst_sent.set()
            await socket.wait_closed()
            codes.append(socket.close_code)

        options = {"max_queue": 1, "close_timeout": 0.25}
        async with served(respond, websocket_connection_options=options) as session:
            stream = session.ws.stream_turn({"model": "m"}, [USER1], lambda x: x)
            assert (await anext(stream)).delta == "first"
            await burst_sent.wait()
            await stream.aclose()
            assert not session.ws.busy
        assert codes == [1000]


@asynccontextmanager
async def served(respond, **options):
    """A session on a server of this computer, through the client of the SDK."""
    async with serve(respond, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        client = AsyncOpenAI(api_key="test", base_url=f"http://127.0.0.1:{port}/v1")
        session = Session()
        session.ws = ResponsesWSSession(lambda: client.responses.connect(**options))
        try:
            yield session
        finally:
            await session.ws.close()
            await client.close()
