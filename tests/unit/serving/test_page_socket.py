"""A page that stands still: its connection is open, and it reads nothing."""

import asyncio
import base64
import socket

import uvicorn

from kohakuterrarium.serving.page_socket import PageSocket
from tests.helpers.waiting import wait_until

ASK = (
    "GET / HTTP/1.1\r\nHost: kt\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
    f"Sec-WebSocket-Key: {base64.b64encode(bytes(16)).decode()}\r\n"
    "Sec-WebSocket-Version: 13\r\n\r\n"
)


async def test_a_page_that_reads_nothing_is_let_go():
    """Else the server keeps all that is said to it, for as long as it stands still."""
    ended = asyncio.Event()

    async def talk(scope, receive, send):
        await receive()
        await send({"type": "websocket.accept"})

        async def say():
            while True:
                await send({"type": "websocket.send", "bytes": bytes(100_000)})

        saying = asyncio.create_task(say())
        while (await receive())["type"] != "websocket.disconnect":
            pass
        saying.cancel()
        ended.set()

    server = uvicorn.Server(
        uvicorn.Config(
            talk,
            port=0,
            lifespan="off",
            log_config=None,
            ws=PageSocket,
            ws_ping_interval=0.05,
            ws_ping_timeout=0.05,
        )
    )
    serving = asyncio.create_task(server.serve())
    await wait_until(lambda: server.started, what="the server")
    with socket.create_connection(server.servers[0].sockets[0].getsockname()) as page:
        page.sendall(ASK.encode())
        await wait_until(ended.is_set, what="the connection to end", timeout=10)
    server.should_exit = True
    await serving
