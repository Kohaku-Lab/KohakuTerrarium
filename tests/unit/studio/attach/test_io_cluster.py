"""Unit tests for :mod:`kohakuterrarium.studio.attach.io_cluster`."""

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import WebSocketDisconnect

from kohakuterrarium.studio.attach import io_cluster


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
    def __init__(self, creature_id):
        self.stream_id = f"s-{creature_id}"
        self.start_response = {}
        self.closed = False

    def __aiter__(self):
        return self

    async def __anext__(self):
        await asyncio.Event().wait()

    async def aclose(self):
        self.closed = True


class _Service:
    demux = None

    def __init__(self, *infos):
        self._infos = infos
        self._home = {i.creature_id: "w2" if i is BRAVO else "w1" for i in infos}
        self.host = self
        self.inputs = []

    def _cluster_members_for(self, sid):
        return [("w1", "g1"), ("w2", "g2")]

    async def list_creatures(self):
        return self._infos

    async def request(self, *, to_node, namespace, type, body, timeout):
        self.inputs.append((to_node, body["stream_id"], body["frame"]["content"]))


class _Socket:
    def __init__(self, *frames):
        self._frames = list(frames)
        self.sent = []

    async def send_json(self, frame):
        self.sent.append(frame)

    async def receive_json(self):
        if not self._frames:
            await asyncio.sleep(0.01)
            raise WebSocketDisconnect()
        return self._frames.pop(0)


@pytest.fixture
def opened(monkeypatch):
    """Creature id -> stream for each upstream; ``fail`` names workers to refuse."""
    streams = {}
    fail = set()

    async def _open(*, target_node, body, **_kw):
        if target_node in fail:
            raise ConnectionError(f"{target_node} is unreachable")
        stream = _Stream(body["creature_id"])
        streams[body["creature_id"]] = (target_node, body["session_id"], stream)
        return stream

    monkeypatch.setattr(io_cluster.RemoteStream, "open", _open)
    return SimpleNamespace(streams=streams, fail=fail)


def _input(content, target=""):
    return {"type": "input", "content": content, "target": target}


async def _attach(service, bound, *frames):
    socket = _Socket(*frames)
    with pytest.raises(WebSocketDisconnect):
        await io_cluster.attach_io_cluster(socket, service, "g1", bound)
    return socket


class TestClusterMembership:
    async def test_only_the_clusters_creatures_are_attached_and_addressed(self, opened):
        service = _Service(CAROL, ALPHA, BRAVO)
        socket = await _attach(
            service,
            "bravo",
            _input("default"),
            _input("a", "alpha"),
            _input("b", "bravo_1"),
            _input("leak", "carol"),
            _input("leak", "carol_1"),
        )
        assert {c: s[:2] for c, s in opened.streams.items()} == {
            "alpha_1": ("w1", "g1"),
            "bravo_1": ("w2", "g2"),
        }
        assert service.inputs == [
            ("w2", "s-bravo_1", "default"),
            ("w1", "s-alpha_1", "a"),
            ("w2", "s-bravo_1", "b"),
        ]
        refused = [f["source"] for f in socket.sent if f["type"] == "error"]
        assert refused == ["carol", "carol_1"]
        assert all(s[2].closed for s in opened.streams.values())

    async def test_a_renamed_creature_keeps_its_earlier_name(self, opened):
        renamed = _info("alpha_1", "zed", "g1")
        renamed.config_name = "alpha"
        service = _Service(CAROL, renamed, BRAVO)
        await _attach(service, "alpha", _input("hi"), _input("a", "alpha"))
        assert service.inputs == [
            ("w1", "s-alpha_1", "hi"),
            ("w1", "s-alpha_1", "a"),
        ]

    async def test_root_means_the_clusters_own_privileged_creature(self, opened):
        service = _Service(CAROL, ALPHA, BRAVO)
        await _attach(service, "root", _input("hi"))
        assert service.inputs == [("w2", "s-bravo_1", "hi")]

    @pytest.mark.parametrize("bound", ["alpha_1", "alpha", "carol_1", "carol"])
    async def test_stopped_or_foreign_creature_is_not_found(self, opened, bound):
        # Alpha is gone; carol still runs on the worker that hosted it.
        with pytest.raises(KeyError):
            await io_cluster.attach_io_cluster(
                _Socket(), _Service(CAROL, BRAVO), "g1", bound
            )
        assert opened.streams == {}

    async def test_unreachable_worker_of_the_bound_creature(self, opened):
        opened.fail.add("w1")
        service = _Service(ALPHA, BRAVO)
        with pytest.raises(KeyError):
            await io_cluster.attach_io_cluster(_Socket(), service, "g1", "alpha")
        assert opened.streams["bravo_1"][2].closed
        await _attach(service, "bravo", _input("still here"))
        assert service.inputs == [("w2", "s-bravo_1", "still here")]
