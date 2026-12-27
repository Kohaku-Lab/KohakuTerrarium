"""No name service hears of a new public name before the name's own servers know it."""

import asyncio

import httpx
import pytest

from kohakuterrarium.hosting.tunnel import names

NAME = "red-cat.trycloudflare.com"


class _OwnServer(asyncio.DatagramProtocol):
    """The server of the domain; it knows the name from the third question on."""

    def __init__(self, authoritative):
        self.asked = 0
        self._flags = 0x84 if authoritative else 0x80

    def connection_made(self, transport):
        self._transport = transport

    def datagram_received(self, data, sender):
        self.asked += 1
        assert b"\x07red-cat\x0dtrycloudflare\x03com\x00" in data
        known = self.asked > 2
        head = data[:2] + bytes([self._flags, 0 if known else 3, 0, 1, 0, known])
        self._transport.sendto(head + bytes(4) + data[12:], sender)


@pytest.fixture
async def look_up(monkeypatch):
    """Wait for ``NAME``; returns who was asked, in order."""
    real, client = asyncio.sleep, httpx.AsyncClient
    monkeypatch.setattr(names.asyncio, "sleep", lambda _: real(0))

    async def wait(servers, service, *, authoritative=True):
        asked = []

        def handle(request):
            name, kind = (request.url.params[key] for key in ("name", "type"))
            asked.append(kind)
            if kind == "NS":
                assert name == "trycloudflare.com"
                return httpx.Response(200, json={"Answer": servers})
            assert name == NAME
            return httpx.Response(200, json=service[min(asked.count("A"), 2) - 1])

        monkeypatch.setattr(
            names.httpx,
            "AsyncClient",
            lambda **_: client(transport=httpx.MockTransport(handle)),
        )
        transport, own = await asyncio.get_running_loop().create_datagram_endpoint(
            lambda: _OwnServer(authoritative), local_addr=("127.0.0.1", 0)
        )
        monkeypatch.setattr(names, "DNS_PORT", transport.get_extra_info("sockname")[1])
        try:
            await names.wait_for_name(NAME)
        finally:
            transport.close()
        return asked, own.asked

    return wait


HERE = [{"data": "127.0.0.1."}]
LATER = [{"Status": 3}, {"Status": 0, "Answer": [{"data": "104.16.0.1"}]}]


async def test_only_the_names_own_servers_are_asked(look_up):
    assert await look_up(HERE, LATER) == (["NS"], 3)


@pytest.mark.parametrize(
    ("servers", "authoritative", "own"), [([], True, 0), (HERE, False, 1)]
)
async def test_without_them_the_name_service_is(look_up, servers, authoritative, own):
    """They are not found, or somebody on the way answers in their place."""
    found = await look_up(servers, LATER, authoritative=authoritative)
    assert found == (["NS", "A", "A"], own)


async def test_nobody_waits_for_a_name_that_nobody_can_say_anything_about(look_up):
    nonsense = ["not what was asked for"] * 2
    assert await look_up([], nonsense) == (["NS", "A"], 0)
    assert await look_up("no list", nonsense) == (["NS"], 0)


async def test_a_name_that_stays_unknown_is_given_up(look_up, monkeypatch):
    monkeypatch.setattr(names, "_NAME_SECONDS", 0.05)
    asked, _ = await look_up([], [{"Status": 3}] * 2)
    assert "A" in asked
