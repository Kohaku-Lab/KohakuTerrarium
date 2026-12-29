"""The change feed of the server, as ktui hears it."""

import asyncio
import json

from websockets.asyncio.server import serve

from kohakuterrarium.terminal.ktui.remote.news import ASKED, follow_news
from kohakuterrarium.terminal.ktui.remote.session import RemoteError, RemoteSession


async def test_news_are_heard_after_a_look_that_failed():
    looks = []
    second = asyncio.Event()

    async def feed(ws):
        wanted = ["session:s1", *ASKED, "given", "node"]
        assert json.loads(await ws.recv()) == {"watch": wanted}
        for _ in range(2):
            await ws.send(json.dumps({"type": "changed", "kinds": ["session:s1"]}))
        await ws.wait_closed()

    async def look(announce=True):
        looks.append(announce)
        if len(looks) == 1:
            raise RemoteError("no answer")
        second.set()

    async with serve(feed, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        session = RemoteSession(f"http://127.0.0.1:{port}", "s1", token="")
        session.refresh_creatures = look
        following = asyncio.create_task(follow_news(session))
        try:
            await asyncio.wait_for(second.wait(), 30)
        finally:
            following.cancel()
            await session.close()
