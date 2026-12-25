"""A server answers on after clients that broke off while they connected.

On Windows, Python up to 3.13 closes the listener at the first of them.
"""

import asyncio
import socket
import struct
import sys

from kohakuterrarium.utils.network.listening import keep_listening

# ``SO_LINGER``: the connection is reset when it is closed.
NO_GOODBYE = struct.pack("hh" if sys.platform == "win32" else "ii", 1, 0)


def _break_off(port: int, times: int) -> None:
    for _ in range(times):
        with socket.socket() as client:
            client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, NO_GOODBYE)
            client.connect(("127.0.0.1", port))


async def test_a_server_outlives_clients_that_break_off():
    keep_listening()
    faults = []
    asyncio.get_running_loop().set_exception_handler(
        lambda _, told: faults.append(told)
    )

    async def answer(reader, writer):
        try:
            writer.write(await reader.readline())
            await writer.drain()
        except ConnectionError:
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(answer, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    # The loop stands still meanwhile, so that they are gone before it looks. A listener
    # has room for a hundred that wait.
    _break_off(port, 60)
    for word in (b"one\n", b"two\n"):
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection("127.0.0.1", port), 10
        )
        writer.write(word)
        assert await asyncio.wait_for(reader.readline(), 10) == word
        writer.close()

    server.close()
    await asyncio.wait_for(server.wait_closed(), 10)
    try:
        await asyncio.open_connection("127.0.0.1", port)
    except OSError:
        pass
    else:
        raise AssertionError("a closed server still listens")
    assert not [told for told in faults if "Accept" in told["message"]]
