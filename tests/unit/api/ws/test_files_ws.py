"""A caller watches a folder on any machine under the rule of reading its files."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from kohakuterrarium.api.auth.host_paths import HostPaths
from kohakuterrarium.api.ws.files import watch_files
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.machines.node_link import WAYS, node_under_test


class _Client:
    """A browser that only listens."""

    scope = {"subprotocols": []}
    headers: dict = {}

    def __init__(self):
        self.frames = asyncio.Queue()

    async def accept(self, **_):
        pass

    async def close(self, *_):
        self.frames.put_nowait({"type": "closed"})

    async def send_text(self, text):
        await self.send_json(json.loads(text))

    async def send_json(self, frame):
        self.frames.put_nowait(frame)

    async def receive_json(self):
        await asyncio.Event().wait()

    async def next(self):
        return await asyncio.wait_for(self.frames.get(), 20)


async def _watching(folder):
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    agent = engine.get_creature("alice").agent
    agent.executor = SimpleNamespace(_working_dir=str(folder))
    return engine


@pytest.mark.parametrize("way", WAYS)
async def test_an_ordinary_account_watches_what_it_may_read(tmp_path, monkeypatch, way):
    """Its working directory lies above the data of another account."""
    code = tmp_path / "code"
    monkeypatch.setenv("KT_CONFIG_DIR", str(code / "config"))
    other = code / "config" / "users" / "2"
    other.mkdir(parents=True)
    client = _Client()
    async with node_under_test(await _watching(code), way) as node:
        watching = asyncio.create_task(
            watch_files(client, "alice", service=node.service, paths=HostPaths(1))
        )
        try:
            assert await client.next() == {"type": "ready", "root": str(code)}
            await asyncio.sleep(0.5)
            (other / "key.txt").write_text("x")
            (code / "new.txt").write_text("x")
            change = await client.next()
            # macOS also names the watched folder itself.
            assert {c["path"] for c in change["changes"]} - {"."} == {"new.txt"}
        finally:
            watching.cancel()
            await asyncio.wait({watching})


@pytest.mark.parametrize("way", WAYS)
async def test_the_data_of_another_account_is_not_watched(tmp_path, monkeypatch, way):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    other = tmp_path / "users" / "2"
    other.mkdir(parents=True)
    client = _Client()
    async with node_under_test(await _watching(other), way) as node:
        await watch_files(client, "alice", service=node.service, paths=HostPaths(1))
    assert (await client.next())["type"] == "error"
    assert await client.next() == {"type": "closed"}


async def test_one_without_a_folder_is_told_and_closed():
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    client = _Client()
    async with node_under_test(engine, "local") as node:
        await watch_files(client, "alice", service=node.service, paths=HostPaths(None))
    frame = await client.next()
    assert frame["type"] == "error" and "no working directory" in frame["text"]
    assert await client.next() == {"type": "closed"}
