"""Files of another machine when the line to it is slow or ends."""

import asyncio
import os
import time

import pytest

from kohakuterrarium.laboratory._internal.client import RequestAbortedError
from kohakuterrarium.machines.answers import TerrariumNodeAdapter
from kohakuterrarium.studio.attach.workspace.machine import NodeFiles
from kohakuterrarium.studio.node import operations
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from tests.helpers.machines.lab_sockets import Wire, join, laboratory
from tests.helpers.waiting import wait_until

operations.load()
pytestmark = pytest.mark.timeout(60)

_LOST = (NodeLostError, RequestAbortedError)


async def bytes_of(source, start=0):
    return b"".join([data async for data in source.read(start, source.size)])


class _Line:
    """The files of the worker ``w1``, over a line that can be slow or end."""

    async def __aenter__(self):
        self._laboratory = laboratory(lost_after=60)
        [self.host] = await self._laboratory.__aenter__()
        self.wire = await Wire(self.host).__aenter__()
        self.worker = await join(self.host, "w1", over=self.wire)
        self.engine = Terrarium()
        self._adapter = TerrariumNodeAdapter(self.engine, self.worker)
        service = MultiNodeTerrariumService(host=self.host)
        service.add_remote("w1")
        self.files = NodeFiles(service, "w1", private_closed=False)
        return self

    async def __aexit__(self, *exc):
        await self._adapter.adetach()
        await self.worker.stop()
        await self.wire.__aexit__(*exc)
        await self._laboratory.__aexit__(*exc)
        await self.engine.shutdown()


async def test_messages_get_through_while_files_go_both_ways(tmp_path):
    down, up = os.urandom(1_500_000), os.urandom(1_000_000)
    (tmp_path / "down").write_bytes(down)
    async with _Line() as line:
        waits = []

        async def heard(message):
            waits.append(time.monotonic() - message.body["at"])

        for node, namespace in ((line.host, "text"), (line.worker, "words")):
            node.register_app_extension(namespace, heard)
        line.host.rights.allow("host", "text")

        async def talk():
            while True:
                said = {"type": "x", "body": {"at": time.monotonic()}}
                await line.worker.notify(to_node="_host", namespace="text", **said)
                said["body"] = {"at": time.monotonic()}
                await line.host.notify(to_node="w1", namespace="words", **said)
                await asyncio.sleep(0.05)

        async def pieces():
            yield up

        line.wire.pace = (16384, 0.016)  # 8 Mbit/s
        talking = asyncio.create_task(talk())
        began = time.monotonic()
        source = await line.files.open(str(tmp_path / "down"))
        got, sent = await asyncio.gather(
            bytes_of(source),
            line.files.upload(str(tmp_path / "up"), pieces(), replace=False),
        )
        talking.cancel()
        took = time.monotonic() - began
        assert got == down and sent["size"] == len(up)
        assert (tmp_path / "up").read_bytes() == up
        waits.sort()
        # One that waited for a file would wait for most of that time.
        assert len(waits) > 20
        assert waits[len(waits) * 9 // 10] < took / 2


async def test_a_line_that_ends_ends_what_goes_over_it_at_once(tmp_path):
    (tmp_path / "down").write_bytes(os.urandom(3_000_000))
    (tmp_path / "into").mkdir()
    async with _Line() as line:
        line.wire.pace = (16384, 0.016)
        source = await line.files.open(str(tmp_path / "down"))
        got = []

        async def download():
            async for data in source.read(0, source.size):
                got.append(data)

        async def pieces():
            while True:
                yield os.urandom(100_000)
                await asyncio.sleep(0)

        into = tmp_path / "into"
        going = [
            asyncio.create_task(download()),
            asyncio.create_task(
                line.files.upload(str(into / "up"), pieces(), replace=False)
            ),
        ]
        await wait_until(lambda: len(got) > 2 and list(into.iterdir()), timeout=20)
        line.wire.cut()
        ended = await asyncio.wait_for(
            asyncio.gather(*going, return_exceptions=True), timeout=30
        )
        assert all(isinstance(one, _LOST) for one in ended), ended
        assert sum(map(len, got)) < source.size
        await wait_until(lambda: not list(into.iterdir()))

        # The user asks again once the machine is back; the rest is enough.
        line.wire.repair()
        line.wire.pace = (65536, 0)
        have = b"".join(got)

        async def again():
            try:
                return await line.files.open(str(tmp_path / "down"))
            except (KeyError, *_LOST):
                return None

        for _ in range(300):
            if (anew := await again()) is not None:
                break
            await asyncio.sleep(0.1)
        assert (anew.size, anew.modified) == (source.size, source.modified)
        whole = (tmp_path / "down").read_bytes()
        assert have + await bytes_of(anew, len(have)) == whole
