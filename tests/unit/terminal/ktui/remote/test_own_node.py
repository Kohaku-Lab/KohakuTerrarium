"""What ktui says of the process in which a server runs its creatures, and its one key."""

import asyncio

import httpx
import pytest

from kohakuterrarium.terminal.ktui.remote import session as session_mod
from kohakuterrarium.terminal.ktui.remote.proxies import RemoteCreature
from kohakuterrarium.terminal.ktui.remote.session import RemoteSession


@pytest.mark.parametrize(
    ("state", "home", "says", "asks"),
    [
        ({"state": "ready"}, "_host", "", ""),
        ({"state": "busy"}, "_host", "", ""),
        ({"state": "busy", "hangs": True}, "_host", "have not answered", "restart"),
        # one of another machine works on
        ({"state": "busy", "hangs": True}, "far", "", ""),
        ({"state": "restarting"}, "_host", "is starting again", ""),
        ({"state": "stopped"}, "_host", "waits now", "start"),
        ({"state": "stopped", "next_try": 0}, "_host", "tries again", "start"),
    ],
)
async def test_what_is_said_and_what_the_key_asks_for(state, home, says, asks):
    told = {"separate": True, "since": 0, "next_try": None, "hangs": False, **state}
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            asked.append(request.url.path)
            return httpx.Response(200, json={**told, "state": "ready", "hangs": False})
        return httpx.Response(200, json=told)

    session = RemoteSession("http://127.0.0.1:1", "s1", token="")
    await session.http.aclose()
    session.http = httpx.AsyncClient(
        base_url=session.base_url, transport=httpx.MockTransport(answer)
    )
    info = {"creature_id": "c", "name": "c", "home_node": home}
    session.creatures["c"] = RemoteCreature(session, info)
    try:
        await session.node.read()
        assert says in session.node.sentence
        assert bool(session.node.sentence) == bool(says)
        await session.node.start_again()
        assert asked == ([f"/api/node/{asks}"] if asks else [])
        if asks:
            assert session.node.sentence == "", "it is over"
    finally:
        await session.close()


async def test_a_terminal_opens_while_the_creatures_do_not_answer(monkeypatch):
    """It could not say what holds them up, nor offer the key, if it waited for them."""
    monkeypatch.setattr(session_mod, "OPEN_SECONDS", 0.01)

    async def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/s1/creatures"):
            return httpx.Response(200, json=[{"creature_id": "c", "name": "c"}])
        if "/creatures/" in request.url.path:
            await asyncio.Event().wait()
        return httpx.Response(200, json=[])

    session = RemoteSession("http://127.0.0.1:1", "s1", token="")
    await session.http.aclose()
    session.http = httpx.AsyncClient(
        base_url=session.base_url, transport=httpx.MockTransport(answer)
    )
    try:
        await asyncio.wait_for(session.open(), 30)
        assert list(session.creatures) == ["c"]
    finally:
        await session.close()
