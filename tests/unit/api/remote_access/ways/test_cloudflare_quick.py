"""The whole switch over a stand-in of cloudflared that leads back to this computer."""

import asyncio
import json
import sys

import httpx
import pytest

from kohakuterrarium.api.remote_access.check.outside import try_to_get_in
from kohakuterrarium.api.remote_access.manager import RemoteAccess, Timing
from kohakuterrarium.api.remote_access.ways import cloudflare_quick
from kohakuterrarium.api.remote_access.ways.cloudflare_quick import (
    CloudflareQuickWay,
    wait_for_name,
)
from kohakuterrarium.api.remote_access.ways.base import WayError
from kohakuterrarium.serving.tunnel.cloudflared.program import ProgramError
from kohakuterrarium.serving.tunnel.cloudflared.quick import quick_command

from tests.helpers import fake_cloudflared

ORIGIN = f"https://{fake_cloudflared.NAME}.trycloudflare.com"
TIMING = Timing(first_answer=2, retry=0.05, longest_retry=0.1)


class _Program:
    present = available = True
    size = 0
    broken = None

    def path(self):
        if self.broken:
            raise ProgramError(self.broken)
        return "cloudflared"


class _Internet(httpx.AsyncBaseTransport):
    """Leads the public name to the stand-in, the way Cloudflare would."""

    def __init__(self, folder):
        self._folder = folder
        self._inner = httpx.AsyncHTTPTransport()

    async def handle_async_request(self, request):
        port = json.loads((self._folder / "about.json").read_text())["port"]
        assert request.headers["host"] == ORIGIN.removeprefix("https://")
        here = request.url.copy_with(scheme="http", host="127.0.0.1", port=port)
        sent = httpx.Request(
            request.method, here, headers=request.headers, stream=request.stream
        )
        return await self._inner.handle_async_request(sent)


@pytest.fixture
async def opened(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    names = []

    async def name_known(name):
        names.append(name)

    def command(program, port, config):
        given = quick_command(program, port, config)[1:]
        return [sys.executable, fake_cloudflared.__file__, str(tmp_path), *given]

    checks = []

    async def check(origin, proof):
        checks.append(await try_to_get_in(origin, proof, _Internet(tmp_path)))
        return checks[-1]

    async def kt(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"kt"})

    way = CloudflareQuickWay(tmp_path, _Program(), name_known, command)
    remote = RemoteAccess(kt, ways=[way], timing=TIMING, check=check)
    remote.checks, remote.names, remote.way = checks, names, way
    yield remote
    await remote.close()


async def _until(remote, state):
    async with asyncio.timeout(20):
        while remote.status()["state"] != state:
            await asyncio.sleep(0.02)
    return remote.status()


async def test_open_pair_lose_the_connection_and_close(opened, tmp_path):
    await opened.open("cloudflare_quick")
    status = await _until(opened, "open")
    assert status["address"] == ORIGIN and opened.checks == ["blocked"]
    assert opened.names == [ORIGIN.removeprefix("https://")]
    code = status["code"]["link"].partition("#pair=")[2]
    async with httpx.AsyncClient(
        base_url=ORIGIN, transport=_Internet(tmp_path)
    ) as phone:
        assert (await phone.get("/")).status_code == 401
        started = (await phone.post("/pair/start", json={"code": code})).json()
        opened.desk.answer(opened.desk.request.id, True)
        ticket = {"ticket": started["ticket"]}
        paired = await phone.post("/pair/wait", json=ticket)
        assert paired.headers["set-cookie"].startswith("__Host-kt_device=")
        assert (await phone.get("/")).text == "kt"

        # Cloudflare lost the program and took it back: KT looks again.
        (tmp_path / "again").touch()
        async with asyncio.timeout(20):
            while len(opened.checks) < 2:
                await asyncio.sleep(0.02)
        await _until(opened, "open")

    await opened.close()
    assert opened.status()["devices"] == []
    with pytest.raises(OSError):
        port = json.loads((tmp_path / "about.json").read_text())["port"]
        await asyncio.open_connection("127.0.0.1", port)


async def test_a_program_that_ends_closes_the_entrance(opened, tmp_path):
    await opened.open("cloudflare_quick")
    await _until(opened, "open")
    (tmp_path / "end").touch()
    assert (await _until(opened, "closed"))["reason"] == "tunnel_ended"


async def test_a_tunnel_that_leads_past_the_entrance_is_closed(opened, tmp_path):
    async def answer(reader, writer):
        await reader.readuntil(b"\r\n\r\n")
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nkt")
        await writer.drain()
        writer.close()

    kt = await asyncio.start_server(answer, "127.0.0.1", 0)
    port = kt.sockets[0].getsockname()[1]
    (tmp_path / "past_the_entrance").write_text(str(port))
    await opened.open("cloudflare_quick")
    status = await _until(opened, "closed")
    assert status["reason"] == "not_protected" and opened.checks == ["open"]
    kt.close()


async def test_without_the_program_it_offers_a_download_and_does_not_open(opened):
    program = opened.way.program
    program.present = False
    before = opened.version
    offered = opened.status()["ways"][0]
    assert offered["missing"] == "program_missing"
    assert offered["download"]["source"] == "github.com/cloudflare/cloudflared"
    with pytest.raises(WayError, match="program_missing"):
        await opened.open("cloudflare_quick")
    program.download = lambda progress: setattr(program, "present", True)
    opened.download("cloudflare_quick")
    async with asyncio.timeout(20):
        while opened.status()["ways"][0]["missing"]:
            await asyncio.sleep(0.01)
    assert opened.version > before
    program.present = program.available = False
    assert opened.status()["ways"][0]["missing"] == "not_supported"


async def test_what_can_go_wrong_before_the_address(opened, tmp_path):
    (tmp_path / "refuse").touch()
    await opened.open("cloudflare_quick")
    assert (await _until(opened, "closed"))["reason"] == "tunnel_failed"
    opened.way.program.broken = "fingerprint_wrong"
    await opened.open("cloudflare_quick")
    assert (await _until(opened, "closed"))["reason"] == "fingerprint_wrong"


async def test_closing_while_it_connects_leaves_no_program(opened, tmp_path):
    waiting = asyncio.Event()

    async def never(name):
        waiting.set()
        await asyncio.Event().wait()

    opened.way._name_known = never
    await opened.open("cloudflare_quick")
    await asyncio.wait_for(waiting.wait(), 20)
    await opened.close()
    port = json.loads((tmp_path / "about.json").read_text())["port"]
    with pytest.raises(OSError):
        await asyncio.open_connection("127.0.0.1", port)


async def test_a_new_name_is_waited_for_and_then_given_up(monkeypatch):
    answers = [{"Status": 3}, {"Status": 0, "Answer": [{"data": "104.16.0.1"}]}]
    asked = []

    def handle(request):
        asked.append(request.url.params["name"])
        return httpx.Response(200, json=answers[min(len(asked), len(answers)) - 1])

    client = httpx.AsyncClient
    monkeypatch.setattr(
        cloudflare_quick.httpx,
        "AsyncClient",
        lambda **_: client(transport=httpx.MockTransport(handle)),
    )
    real = asyncio.sleep
    monkeypatch.setattr(cloudflare_quick.asyncio, "sleep", lambda _: real(0))
    await wait_for_name("a.trycloudflare.com")
    assert asked == ["a.trycloudflare.com"] * 2
    answers[1] = "not what was asked for"
    monkeypatch.setattr(cloudflare_quick, "_NAME_SECONDS", 0.05)
    await wait_for_name("b.trycloudflare.com")
