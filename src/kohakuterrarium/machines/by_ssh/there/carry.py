"""Between the line to KT and the socket file of the worker here."""

import asyncio
import os

from kohakuterrarium.hypha.there.streams import Port
from kohakuterrarium.machines.by_ssh.flow import PIECE, Flow


async def carry(port: Port, socket: str) -> None:
    """Carry bytes until the worker or KT is gone."""
    if os.stat(os.path.dirname(socket)).st_uid != os.getuid():
        raise PermissionError("the socket file of the worker belongs to somebody else")
    reader, writer = await asyncio.open_unix_connection(socket)
    flow = Flow(port.send, port.receive_bytes)
    await port.send({"ready": True})

    async def to_worker() -> None:
        while data := await flow.read():
            writer.write(data)
            await writer.drain()

    async def from_worker() -> None:
        while data := await reader.read(PIECE):
            await flow.write(data)

    tasks = [asyncio.create_task(one()) for one in (flow.run, to_worker, from_worker)]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        await flow.end()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        writer.close()


__all__ = ["carry"]
