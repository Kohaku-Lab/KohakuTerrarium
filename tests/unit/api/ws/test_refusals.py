"""A socket that cannot do what it is for says so and closes, also when nobody listens."""

import asyncio

import pytest
from starlette.websockets import WebSocketDisconnect

from kohakuterrarium.api.ws import io, logs, observer
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService


class _Socket:
    """A browser that is there, or one that went away without a word."""

    app = None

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


@pytest.mark.parametrize("gone", [False, True])
@pytest.mark.parametrize(
    "open_it, error, words",
    [
        (_chat, KeyError("ghost"), "creature 'ghost' not found"),
        (_chat, RuntimeError("no model"), "no model"),
        (_logs, OSError("no such disk"), "no such disk"),
        (_channels, None, "session 'ghost' not found"),
    ],
)
async def test_the_reason_is_told_and_the_socket_closed(
    monkeypatch, open_it, error, words, gone
):
    socket = _Socket(gone)
    await open_it(socket, monkeypatch, error)
    told = [(f["type"], f.get("content", f.get("text"))) for f in socket.frames]
    assert told == ([] if gone else [("error", words)])
    assert socket.closed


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


@pytest.mark.parametrize("open_it", [_chat, _logs])
async def test_a_browser_that_leaves_is_no_error(monkeypatch, open_it):
    socket = _Socket(False)
    await open_it(socket, monkeypatch, WebSocketDisconnect())
    assert socket.frames == []


async def test_a_server_without_a_log_file_says_so(monkeypatch):
    monkeypatch.setattr(logs, "current_log_path", lambda: None)
    socket = _Socket(False)
    await logs.tail_logs(socket)
    assert "no log file" in socket.frames[0]["text"] and socket.closed


async def test_a_client_that_left_before_it_was_attached_is_no_fault(monkeypatch):
    socket = _Socket(True)

    async def accept(**_):
        raise OSError("client gone")

    async def attach(*_a, attached, **_k):
        await attached()

    socket.accept = accept
    monkeypatch.setattr(io, "attach_io", attach)
    await io.session_creature_chat(socket, "g", "ghost", service=object())
    assert not socket.closed, "nothing is told to a client that is not there"
