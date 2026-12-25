"""Unit tests for the terminal and file-watch endpoints over a service of nodes."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from kohakuterrarium.api.auth.host_paths import HostPaths
from kohakuterrarium.api.ws import files as files_ws
from kohakuterrarium.api.ws import pty as pty_ws
from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.studio.attach.bridge import NODE_LOST_CLOSE_CODE
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.terrarium.service.node.stream import NodeStream


class _Socket:
    def __init__(self, *, gone=False):
        self.sent = []
        self.closed = None
        self.gone = gone

    async def send_text(self, text):
        await self.send_json(json.loads(text))

    async def send_json(self, frame):
        if self.gone:
            raise RuntimeError("socket gone")
        self.sent.append(frame)

    async def receive_json(self):
        await _never()

    async def close(self, code=1000, reason=""):
        if self.gone:
            raise RuntimeError("socket gone")
        self.closed = code


async def _never():
    await asyncio.Event().wait()


class _Stream(NodeStream):
    def __init__(self, setup, *frames):
        self.setup = setup
        self.frames = list(frames)
        self.left = False

    async def __anext__(self):
        if not self.frames:
            raise StopAsyncIteration
        frame = self.frames.pop(0)
        if isinstance(frame, Exception):
            raise frame
        return frame

    async def aclose(self):
        self.left = True


class _Service:
    """``bob`` in session g2 and ``alice`` in g1; one prepared stream."""

    def __init__(self, stream=None, error=None):
        self._infos = [
            SimpleNamespace(
                creature_id=f"{name}_1",
                name=name,
                config_name=name,
                graph_id=graph,
                is_privileged=False,
            )
            for name, graph in (("bob", "g2"), ("alice", "g1"))
        ]
        self.stream = stream or _Stream({})
        self.error = error
        self.opened = []

    async def list_creatures(self):
        return self._infos

    async def node_stream(self, name, args, *, creature):
        self.opened.append((name, args, creature))
        if self.error is not None:
            raise self.error
        return self.stream


@pytest.fixture(autouse=True)
def accepted(monkeypatch):
    async def _accept(websocket):
        return None

    monkeypatch.setattr(pty_ws, "accept_with_auth_echo", _accept)
    monkeypatch.setattr(files_ws, "accept_with_auth_echo", _accept)


class TestTerminal:
    @pytest.mark.parametrize("ref", ["alice_1", "alice"])
    async def test_opens_for_the_sessions_creature(self, ref):
        service = _Service(_Stream({"cwd": "/w"}, {"type": "output", "data": "$ "}))
        socket = _Socket()
        await pty_ws.session_pty_ws(socket, "g1", ref, service)
        assert service.opened == [
            ("attach.terminal", {"creature_id": "alice_1"}, "alice_1")
        ]
        assert socket.sent == [{"type": "output", "data": "$ "}]
        assert (socket.closed, service.stream.left) == (1000, True)

    @pytest.mark.parametrize("ref", ["bob_1", "bob"])
    async def test_not_for_another_sessions_creature(self, ref):
        service, socket = _Service(), _Socket()
        await pty_ws.session_pty_ws(socket, "g1", ref, service)
        assert service.opened == []
        assert socket.sent == [{"type": "error", "data": f"creature {ref!r} not found"}]
        assert socket.closed == 1000

    async def test_a_shell_that_cannot_start_says_why(self):
        socket = _Socket()
        service = _Service(error=RuntimeError("no shell"))
        await pty_ws.session_pty_ws(socket, "g1", "alice", service)
        assert socket.sent == [{"type": "error", "data": "no shell"}]
        assert socket.closed == 1000

    async def test_a_client_that_left_ends_quietly(self):
        service = _Service(error=RuntimeError("no shell"))
        await pty_ws.session_pty_ws(_Socket(gone=True), "g1", "alice", service)

    async def test_a_lost_node_closes_the_socket_with_its_own_code(self):
        socket = _Socket()
        service = _Service(_Stream({}, NodeLostError("w1 is gone")))
        await pty_ws.session_pty_ws(socket, "g1", "alice", service)
        assert (socket.sent, socket.closed) == ([], NODE_LOST_CLOSE_CODE)


def _change(*paths):
    changes = [
        {"path": str(p), "abs_path": str(p), "action": "modified"} for p in paths
    ]
    return {"type": "change", "changes": changes}


class TestFileWatch:
    async def _watch(self, service, paths):
        socket = _Socket()
        await files_ws.watch_files(socket, "alice", service=service, paths=paths)
        return socket

    async def test_an_operator_watches_any_node(self):
        stream = _Stream({"node": "w1", "root": "/w"}, _change("/w/a.py"))
        socket = await self._watch(_Service(stream), HostPaths(everything=True))
        assert socket.sent == [_change("/w/a.py")]

    async def test_private_paths_of_this_machine_are_left_out(self, tmp_path):
        private = tmp_path / "private"
        private.mkdir()
        stream = _Stream(
            {"node": "_host", "root": str(tmp_path)},
            {"type": "ready", "root": str(tmp_path)},
            _change(private / "key"),
            _change(tmp_path / "a.py", private / "key"),
        )
        paths = HostPaths(everything=False)
        paths.refuses = lambda path: str(path).startswith(str(private))
        socket = await self._watch(_Service(stream), paths)
        assert socket.sent == [
            {"type": "ready", "root": str(tmp_path)},
            _change(tmp_path / "a.py"),
        ]

    @pytest.mark.parametrize("limited", [True, False])
    async def test_the_node_has_judged_the_paths_of_a_limited_account(self, limited):
        """``test_limited_caller`` shows that it does."""
        stream = _Stream({"node": "w1", "root": "/w"}, _change("/w/a.py"))
        socket = await self._watch(_Service(stream), HostPaths(limited=limited))
        assert socket.sent == [_change("/w/a.py")]
        assert stream.left

    async def test_a_closed_folder_is_refused_with_the_reason_of_the_node(self):
        service = _Service(error=WorkspaceFileError("denied", "not available"))
        socket = await self._watch(service, HostPaths(limited=True))
        assert socket.sent == [{"type": "error", "text": "not available"}]
