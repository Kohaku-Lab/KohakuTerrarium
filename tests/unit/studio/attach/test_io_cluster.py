"""Unit tests for :mod:`kohakuterrarium.studio.attach.io_cluster`."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import WebSocketDisconnect

from kohakuterrarium.studio.attach import io_cluster
from kohakuterrarium.studio.attach.bridge import NODE_LOST_CLOSE_CODE
from kohakuterrarium.terrarium.service.node.link import NodeLostError


def _info(creature_id, name, graph_id, *, privileged=False):
    return SimpleNamespace(
        creature_id=creature_id,
        name=name,
        graph_id=graph_id,
        is_privileged=privileged,
    )


ALPHA = _info("alpha_1", "alpha", "g1")
BRAVO = _info("bravo_1", "bravo", "g2", privileged=True)
# Listed first and on alpha's worker, but in a session of its own.
CAROL = _info("carol_1", "carol", "g9", privileged=True)


class _Stream:
    setup = {}

    def __init__(self, node, creature_id, inputs):
        self._where = (node, creature_id)
        self._inputs = inputs
        self.frames = asyncio.Queue()
        self.closed = False

    def __aiter__(self):
        return self

    async def __anext__(self):
        frame = await self.frames.get()
        if isinstance(frame, Exception):
            raise frame
        return frame

    async def send(self, frame):
        self._inputs.append((*self._where, frame["content"]))

    async def aclose(self):
        self.closed = True


class _Service:
    """Creatures on two nodes; ``unreachable`` nodes refuse every stream."""

    def __init__(self, *infos):
        self._infos = infos
        self.inputs = []
        self.streams = {}
        self.unreachable = set()
        self.on_open = None

    def _cluster_members_for(self, sid):
        return [("w1", "g1"), ("w2", "g2")]

    async def list_creatures(self):
        return self._infos

    async def node_stream(self, name, args, *, creature, node):
        assert name == "attach.chat" and creature == args["creature_id"]
        if node in self.unreachable:
            raise ConnectionError(f"{node} is unreachable")
        stream = _Stream(node, creature, self.inputs)
        self.streams[creature] = (node, args["session_id"], stream)
        if self.on_open is not None:
            self.on_open(creature, stream)
        return stream


class _Socket:
    def __init__(self, *frames):
        self._frames = list(frames)
        self.sent = []
        self.closed = None

    async def send_text(self, text):
        await self.send_json(json.loads(text))

    async def send_json(self, frame):
        self.sent.append(frame)

    async def receive_json(self):
        if not self._frames:
            await asyncio.sleep(0.01)
            raise WebSocketDisconnect()
        return self._frames.pop(0)

    async def close(self, code=1000, reason=""):
        self.closed = code


def _input(content, target=""):
    return {"type": "input", "content": content, "target": target}


async def _attach(service, bound, *frames, **options):
    socket = _Socket(*frames)
    with pytest.raises(WebSocketDisconnect):
        await io_cluster.attach_io_cluster(socket, service, "g1", bound, **options)
    return socket


class TestClusterMembership:
    async def test_only_the_clusters_creatures_are_attached_and_addressed(self):
        service = _Service(CAROL, ALPHA, BRAVO)
        socket = await _attach(
            service,
            "bravo",
            _input("default"),
            _input("a", "alpha"),
            _input("b", "bravo_1"),
            _input("leak", "carol"),
            {**_input("leak", "carol_1"), "event_id": "e1"},
        )
        assert {c: s[:2] for c, s in service.streams.items()} == {
            "alpha_1": ("w1", "g1"),
            "bravo_1": ("w2", "g2"),
        }
        assert service.inputs == [
            ("w2", "bravo_1", "default"),
            ("w1", "alpha_1", "a"),
            ("w2", "bravo_1", "b"),
        ]
        refused = [f for f in socket.sent if f["type"] == "error"]
        assert [f["source"] for f in refused] == ["carol", "carol_1"]
        assert refused[1]["event_id"] == "e1"
        assert all(s[2].closed for s in service.streams.values())

    async def test_a_renamed_creature_keeps_its_earlier_name(self):
        renamed = _info("alpha_1", "zed", "g1")
        renamed.config_name = "alpha"
        service = _Service(CAROL, renamed, BRAVO)
        await _attach(service, "alpha", _input("hi"), _input("a", "alpha"))
        assert service.inputs == [
            ("w1", "alpha_1", "hi"),
            ("w1", "alpha_1", "a"),
        ]

    async def test_root_means_the_clusters_own_privileged_creature(self):
        service = _Service(CAROL, ALPHA, BRAVO)
        await _attach(service, "root", _input("hi"))
        assert service.inputs == [("w2", "bravo_1", "hi")]

    @pytest.mark.parametrize("bound", ["alpha_1", "alpha", "carol_1", "carol"])
    async def test_stopped_or_foreign_creature_is_not_found(self, bound):
        # Alpha is gone; carol still runs on the worker that hosted it.
        service = _Service(CAROL, BRAVO)
        with pytest.raises(KeyError):
            await io_cluster.attach_io_cluster(_Socket(), service, "g1", bound)
        assert service.streams == {}

    async def test_unreachable_worker_of_the_bound_creature(self):
        service = _Service(ALPHA, BRAVO)
        service.unreachable.add("w1")
        with pytest.raises(KeyError):
            await io_cluster.attach_io_cluster(_Socket(), service, "g1", "alpha")
        assert service.streams["bravo_1"][2].closed
        await _attach(service, "bravo", _input("still here"))
        assert service.inputs == [("w2", "bravo_1", "still here")]


class TestClusterFrames:
    @pytest.mark.parametrize("groups", [False, True])
    async def test_copies_of_a_channel_message_are_shown_once(self, groups):
        service = _Service(ALPHA, BRAVO)

        def speak(creature, stream):
            said = {"type": "channel_message", "message_id": "m1", "content": "hi"}
            stream.frames.put_nowait(said)
            stream.frames.put_nowait({"type": "text", "source": creature})

        service.on_open = speak
        socket = await _attach(service, "alpha", groups=groups)
        shown = [one for frame in socket.sent for one in frame.get("frames", [frame])]
        assert (len(socket.sent) < len(shown)) is groups
        kinds = sorted(frame["type"] for frame in shown)
        assert kinds == ["channel_message", "text", "text"]

    async def test_a_lost_node_closes_the_websocket_for_a_new_connection(self):
        service = _Service(ALPHA, BRAVO)

        def lose(creature, stream):
            if creature == "bravo_1":
                stream.frames.put_nowait(NodeLostError("w2 is gone"))

        service.on_open = lose
        socket = await _attach(service, "alpha")
        assert socket.closed == NODE_LOST_CLOSE_CODE

    @pytest.mark.parametrize("kind", ["input_edit", "input_cancel"])
    async def test_a_waiting_input_is_changed_where_it_waits(self, kind):
        service = _Service(ALPHA, BRAVO)
        frame = {"type": kind, "target": "bravo", "event_id": "p1", "content": "new"}
        await _attach(service, "alpha", frame)
        assert service.inputs == [("w2", "bravo_1", "new")]
