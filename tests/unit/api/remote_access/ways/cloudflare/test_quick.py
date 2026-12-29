"""The whole switch over a stand-in of cloudflared that leads back to this computer."""

import asyncio

import httpx
import pytest

from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.api.remote_access.ways import tunneled
from kohakuterrarium.api.remote_access.ways.base import WayError
from kohakuterrarium.api.remote_access.ways.cloudflare.quick import CloudflareQuickWay
from kohakuterrarium.api.remote_access.ways.download import ProgramDownload
from kohakuterrarium.hosting.tunnel.cloudflared.program import ProgramError
from kohakuterrarium.hosting.tunnel.names import wait_for_name

from tests.helpers.network.fake_internet import FakeInternet, name_known
from tests.helpers.network.fake_tunnel_programs import NAME, about, launcher

ORIGIN = f"https://{NAME}.trycloudflare.com"


class _Program:
    present = available = True
    size = 0
    broken = None

    def __init__(self, folder):
        self._path = launcher(folder, "cloudflared")

    def path(self):
        if self.broken:
            raise ProgramError(self.broken)
        return self._path


@pytest.fixture
async def opened(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(tunneled, "_SETTLE_SECONDS", 0.05)

    async def kt(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"kt"})

    program = _Program(tmp_path)
    way = CloudflareQuickWay(tmp_path, ProgramDownload(program), name_known)
    remote = RemoteAccess(kt, ways=[way])
    remote.way = way
    remote.program = program
    yield remote
    await remote.close()


async def _until(remote, state):
    async with asyncio.timeout(30):
        while remote.status()["state"] != state:
            await asyncio.sleep(0.02)
    return remote.status()


async def _pairs(opened, folder) -> httpx.AsyncClient:
    """A phone somewhere else that scans the code and is allowed."""
    code = opened.status()["code"]["link"].partition("#pair=")[2]
    phone = httpx.AsyncClient(base_url=ORIGIN, transport=FakeInternet(folder))
    assert (await phone.get("/")).status_code == 401
    started = (await phone.post("/pair/start", json={"code": code})).json()
    opened.desk.answer(opened.desk.request.id, True)
    ticket = {"ticket": started["ticket"]}
    paired = await phone.post("/pair/wait", json=ticket)
    assert paired.headers["set-cookie"].startswith("__Host-kt_device=")
    return phone


async def test_devices_use_an_address_that_this_computer_never_reaches(
    opened, tmp_path, monkeypatch
):
    """No name service and no address answers KT: the code comes all the same, but not
    before a phone can use it → a phone pairs → minutes pass → it works, and a second one pairs → the program loses its connection and has it again →
    lost again, but a phone gets through → closed."""
    loop, late = asyncio.get_running_loop(), 0.0
    clock = loop.time
    monkeypatch.setattr(loop, "time", lambda: clock() + late)
    waits = asyncio.Event()

    async def name_known(name):
        waits.set()
        await wait_for_name(name)

    opened.way._name_known = name_known
    await opened.open("cloudflare_quick")
    await asyncio.wait_for(waits.wait(), 30)
    late += 30
    await asyncio.sleep(0.05)
    status = opened.status()
    assert (status["state"], status["code"]) == ("opening", None)
    late += 20
    status = await _until(opened, "open")
    assert status["address"] == ORIGIN
    first = await _pairs(opened, tmp_path)
    for _ in range(10):
        late += 60
        await asyncio.sleep(0.01)
    assert opened.status()["state"] == "open"
    assert (await first.get("/")).text == "kt"
    opened.new_code()
    second = await _pairs(opened, tmp_path)
    assert (await second.get("/")).text == "kt"

    opened.new_code()
    code = opened.status()["code"]["text"]
    (tmp_path / "lost").touch()
    status = await _until(opened, "waiting")
    assert (status["reason"], status["code"]) == ("not_connected", None)
    (tmp_path / "again").touch()
    assert (await _until(opened, "open"))["code"]["text"] == code
    (tmp_path / "lost").touch()
    await _until(opened, "waiting")
    assert (await first.get("/")).text == "kt"
    await _until(opened, "open")

    await opened.close()
    assert opened.status()["devices"] == []
    with pytest.raises(OSError):
        port = about(tmp_path)["port"]
        await asyncio.open_connection("127.0.0.1", port)
    await first.aclose()
    await second.aclose()


async def test_a_program_that_ends_closes_the_entrance(opened, tmp_path):
    await opened.open("cloudflare_quick")
    await _until(opened, "open")
    (tmp_path / "end").touch()
    assert (await _until(opened, "closed"))["reason"] == "tunnel_ended"


async def test_without_the_program_it_offers_a_download_and_does_not_open(opened):
    program = opened.program
    program.present = False
    before = opened.version
    offered = opened.status()["ways"][0]
    assert offered["missing"] == "program_missing"
    assert offered["download"]["source"] == "github.com/cloudflare/cloudflared"
    with pytest.raises(WayError, match="program_missing"):
        await opened.open("cloudflare_quick")
    program.download = lambda progress: setattr(program, "present", True)
    opened.download("cloudflare_quick")
    async with asyncio.timeout(30):
        while opened.status()["ways"][0]["missing"]:
            await asyncio.sleep(0.01)
    assert opened.version > before
    program.present = program.available = False
    assert opened.status()["ways"][0]["missing"] == "not_supported"


async def test_what_can_go_wrong_before_the_address(opened, tmp_path):
    (tmp_path / "refuse").touch()
    await opened.open("cloudflare_quick")
    assert (await _until(opened, "closed"))["reason"] == "tunnel_failed"
    opened.program.broken = "fingerprint_wrong"
    await opened.open("cloudflare_quick")
    assert (await _until(opened, "closed"))["reason"] == "fingerprint_wrong"


async def test_closing_while_it_connects_leaves_no_program(opened, tmp_path):
    waiting = asyncio.Event()

    async def never(name):
        waiting.set()
        await asyncio.Event().wait()

    opened.way._name_known = never
    await opened.open("cloudflare_quick")
    await asyncio.wait_for(waiting.wait(), 30)
    await opened.close()
    port = about(tmp_path)["port"]
    with pytest.raises(OSError):
        await asyncio.open_connection("127.0.0.1", port)
