"""A socket that cannot do what it is for says so and closes, also when nobody listens."""

import asyncio

import pytest
from fastapi import WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from kohakuterrarium.api.ws import io, logs, observer, pty, runtime_graph
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


class _Socket:
    """A browser that is there, or one that went away without a word."""

    app = None
    client_state = application_state = WebSocketState.CONNECTED

    def __init__(self, gone):
        self.gone, self.frames, self.closed = gone, [], False

    async def accept(self, **_):
        pass

    async def send_json(self, frame):
        if self.gone:
            raise RuntimeError("socket gone")
        self.frames.append(frame)

    async def close(self, *_, **__):
        self.closed = True


async def _chat(socket, monkeypatch, error):
    async def attach(*_a, **_k):
        raise error

    monkeypatch.setattr(io, "attach_io", attach)
    await io.session_creature_chat(socket, "g", "ghost", service=object())


async def _logs(socket, monkeypatch, error):
    async def follow(*_a):
        raise error

    monkeypatch.setattr(logs, "current_log_path", lambda: "kt.log")
    monkeypatch.setattr(logs, "follow_logs", follow)
    await logs.tail_logs(socket)


async def _channels(socket, _monkeypatch, _error):
    service = LocalTerrariumService(Terrarium())
    await observer.session_channel_observer(socket, "ghost", service)


async def _terminal(socket, monkeypatch, error):
    async def node_stream(*_a, **_k):
        raise error

    engine = await TestTerrariumBuilder().with_creature("alice").build()
    service = LocalTerrariumService(engine)
    monkeypatch.setattr(service, "node_stream", node_stream)
    graph = engine.get_creature("alice").graph_id
    await pty.session_pty_ws(socket, graph, "alice", service)


async def _graph(socket, monkeypatch, error):
    async def snapshot():
        raise error

    service = LocalTerrariumService(Terrarium())
    monkeypatch.setattr(service, "runtime_graph_snapshot", snapshot)
    await runtime_graph.runtime_graph_stream(socket, service)


@pytest.mark.parametrize("gone", [False, True])
@pytest.mark.parametrize(
    "open_it, error, words",
    [
        (_chat, KeyError("ghost"), "creature 'ghost' not found"),
        (_chat, RuntimeError("no model"), "no model"),
        (_logs, OSError("no such disk"), "no such disk"),
        (_channels, None, "session 'ghost' not found"),
        (_terminal, RuntimeError("no shell"), "no shell"),
        (_graph, RuntimeError("no graph today"), "no graph today"),
    ],
)
async def test_the_reason_is_told_and_the_socket_closed(
    monkeypatch, open_it, error, words, gone
):
    socket = _Socket(gone)
    await open_it(socket, monkeypatch, error)
    told = [set(frame.values()) for frame in socket.frames]
    assert told == ([] if gone else [{"error", words}])
    assert gone or socket.closed


@pytest.mark.parametrize("seconds", [60, 0])
async def test_a_chat_opens_when_nothing_can_be_missed(monkeypatch, seconds):
    """A client reads the history when it opens: what comes before it is attached is lost."""
    socket, opened, answers = _Socket(False), asyncio.Event(), asyncio.Event()

    async def accept(**_):
        opened.set()

    async def attach(*_a, attached, **_k):
        if seconds:
            assert not opened.is_set()
        else:
            # The machine answers only after the connection had to open.
            await opened.wait()
        await attached()
        answers.set()

    socket.accept = accept
    monkeypatch.setattr(io, "OPEN_SECONDS", seconds)
    monkeypatch.setattr(io, "attach_io", attach)
    await io.session_creature_chat(socket, "g", "alice", service=object())
    assert opened.is_set() and answers.is_set()
    assert socket.frames == ([] if seconds else [{"type": "attached"}])


async def test_a_server_without_a_log_file_says_so(monkeypatch):
    monkeypatch.setattr(logs, "current_log_path", lambda: None)
    socket = _Socket(False)
    await logs.tail_logs(socket)
    assert "no log file" in socket.frames[0]["text"] and socket.closed


@pytest.mark.parametrize("is_found", [True, False])
async def test_a_client_that_left_before_it_was_attached_is_no_fault(
    monkeypatch, is_found
):
    socket, tries, left = _Socket(True), [], asyncio.Event()

    async def accept(**_):
        # A connection is opened once, whatever came of it.
        assert not tries
        tries.append(1)
        left.set()
        raise OSError("client gone")

    async def attach(*_a, attached, **_k):
        if is_found:
            await attached()
        # It opened late, and only then it is known that nobody has that name.
        await left.wait()
        raise KeyError("ghost")

    socket.accept = accept
    monkeypatch.setattr(io, "OPEN_SECONDS", 60 if is_found else 0)
    monkeypatch.setattr(io, "attach_io", attach)
    await io.session_creature_chat(socket, "g", "ghost", service=object())
    assert not socket.closed, "nothing is told to a client that is not there"


async def test_a_client_that_leaves_while_its_chat_is_moved_is_no_fault(
    monkeypatch, caplog
):
    """A frame finds the client gone, and the chat, which ends for another reason in the
    same moment, closes the connection once more."""

    async def receive():
        return {"type": "websocket.connect"}

    async def send(message):
        if message["type"] != "websocket.accept":
            raise OSError("client gone")

    async def attach(websocket, *_a, attached, **_k):
        await attached()
        with pytest.raises(WebSocketDisconnect):
            await websocket.send_json({"type": "text"})
        await websocket.close(1012, "team changed")

    scope = {"type": "websocket", "headers": [], "subprotocols": [], "app": None}
    monkeypatch.setattr(io, "attach_io", attach)
    socket = WebSocket(scope, receive, send)
    await io.session_creature_chat(socket, "g", "alice", service=object())
    assert not [one for one in caplog.records if one.levelname == "WARNING"]
