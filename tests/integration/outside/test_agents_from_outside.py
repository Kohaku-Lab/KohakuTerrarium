"""Integration: agents elsewhere use this computer through one open address.

The server, the entrance, the tools and the client of the ``mcp`` package are the real
ones. A stand-in for the tunnel program leads the public name to the entrance.
"""

import asyncio
import json
import time
from contextlib import asynccontextmanager
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient
from mcp.client.auth import OAuthClientProvider
from mcp.shared.auth import OAuthClientMetadata

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.remote_access.opening import Timing
from kohakuterrarium.api.remote_access.ways.cloudflare.quick import CloudflareQuickWay
from kohakuterrarium.api.remote_access.ways.download import ProgramDownload
from kohakuterrarium.api.remote_access.ways import openai
from kohakuterrarium.api.remote_access.ways.ngrok import NgrokWay
from kohakuterrarium.computer.places import known
from kohakuterrarium.computer.settings import save_settings
from kohakuterrarium.mcp.sdk import signed_in

from tests.helpers.network import fake_tunnel_client
from tests.helpers.computer.fake_computer import FakePlace
from tests.helpers.network.fake_internet import FakeInternet, name_known
from tests.helpers.network.fake_tunnel_programs import about, launcher
from tests.helpers.network.mcp_agent import (
    ClientSession,
    ProtocolError,
    client,
    streamable_http_client,
)
from tests.helpers.network.stranger import got_in
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(240)

BASE = "/api/remote-access"
CLAUDE = "https://claude.ai/api/mcp/auth_callback"
PNG = "iVBORw0KGgo="


class _Out(Exception):
    """The agent was sent back without a code."""


class _Keeps:
    """What an agent keeps between two uses."""

    def __init__(self) -> None:
        self.tokens = self.client = None

    async def get_tokens(self):
        return self.tokens

    async def set_tokens(self, tokens):
        self.tokens = tokens

    async def get_client_info(self):
        return self.client

    async def set_client_info(self, client):
        self.client = client


class _Computer:
    """The computer that runs KT: its page, and the internet that leads to it."""

    def __init__(self, folder) -> None:
        self.fake = folder / "fake-tunnel"
        self.internet = FakeInternet(self.fake)
        self.app = create_app()
        self.remote = self.app.state.remote_access
        self.installed = {"ngrok": str(launcher(self.fake, "ngrok"))}
        cloudflared = SimpleNamespace(present=True, available=True)
        cloudflared.path = lambda: launcher(self.fake, "cloudflared")
        for way in (
            NgrokWay(folder, self.installed.get),
            CloudflareQuickWay(folder, ProgramDownload(cloudflared), name_known),
        ):
            self.remote._ways[way.id] = way
        self.asked = 0

    @asynccontextmanager
    async def on(self):
        """The server runs; it is stopped at the end."""
        here = {"base_url": "http://127.0.0.1:8001", "client": ("127.0.0.1", 5000)}
        page = TestClient(self.app, **here)
        await asyncio.to_thread(page.__enter__)
        self.page = page
        try:
            yield self
        finally:
            await asyncio.to_thread(page.__exit__, None, None, None)
            (self.fake / "about.json").unlink(missing_ok=True)

    async def ask(self, method, path, body=None, status=200):
        answer = await asyncio.to_thread(
            self.page.request, method, f"{BASE}{path}", json=body
        )
        assert answer.status_code == status, answer.text
        return answer.json()

    async def agents(self):
        return (await self.ask("GET", ""))["agents"]

    async def until(self, found, seconds=30):
        until = time.monotonic() + seconds
        while not (answer := found(await self.ask("GET", ""))):
            assert time.monotonic() < until
            await asyncio.sleep(0.05)
        return answer

    async def open_for_agents(self, way):
        await self.ask("POST", "/agents/open", {"way": way})
        return await self.until(_open_address)

    def browser(self):
        """A browser or an agent anywhere on the internet."""
        return httpx.AsyncClient(transport=self.internet, timeout=20)

    def signs_in(self, address, keeps, allow=True):
        """An agent whose user answers the question at the computer."""
        back = {}

        async def browse(link):
            async with self.browser() as browser:
                sent = await browser.get(link)
                page = sent.headers["location"]
                assert "Allow" in (await browser.get(page)).text
                step = urlsplit(page)._replace(path="/allow-agent/wait", fragment="")
                ticket = {"ticket": urlsplit(page).fragment}
                shown = (await browser.post(step.geturl(), json=ticket)).json()
                (asks,) = (await self.agents())["requests"]
                assert shown["state"] == "waiting"
                assert (asks["number"], asks["name"], asks["host"]) == (
                    shown["number"],
                    "Claude",
                    "claude.ai",
                )
                self.asked += 1
                answer = f"/agents/requests/{asks['id']}"
                await self.ask("POST", answer, {"allow": allow})
                answered = (await browser.post(step.geturl(), json=ticket)).json()
                back.update(parse_qs(urlsplit(answered["goto"]).query))

        async def returned():
            assert back["iss"] == [address.removesuffix("/mcp")]
            if "error" in back:
                raise _Out(back["error"][0])
            return signed_in(back["code"][0], back["state"][0], back["iss"][0])

        about_it = OAuthClientMetadata(redirect_uris=[CLAUDE], client_name="Claude")
        return OAuthClientProvider(address, about_it, keeps, browse, returned)

    @asynccontextmanager
    async def agent(self, address, sign_in=None):
        """An agent that is connected to ``address``."""
        async with client(self.internet, auth=sign_in, timeout=30) as http:
            async with streamable_http_client(address, http_client=http) as (r, w, _):
                async with ClientSession(r, w) as session:
                    await session.initialize()
                    yield session


def _open_address(status):
    agents = status["agents"]
    return agents["state"] == "open" and agents["address"]


async def _reads(session, name="notes.txt", folder="project"):
    answer = await session.call_tool("read", {"path": name, "workspace_id": folder})
    return answer.content[0].text


async def _starts_beating(session, folder, name):
    """Leave a command behind that lengthens a file all the time; returns the file."""
    code = f"""import time
while True:
    with open({name!r}, "a") as beats:
        beats.write(".")
    time.sleep(0.02)
"""
    asked = {"code": code, "run_in_background": True, "workspace_id": "project"}
    assert not (await session.call_tool("python", asked)).isError
    file = folder / name
    await wait_until(file.exists)
    return file


async def _job(session, tool, **arguments):
    """What a job tool answers; asking about a job is never a failure here."""
    asked = {**arguments, "workspace_id": "project"}
    answer = await session.call_tool(tool, asked)
    assert not answer.isError, answer.content
    return answer.structuredContent


async def _sees_only_that_others_work(session, others):
    """One agent beside another whose first job runs and whose second one is over."""
    runs, over = others
    listed = await _job(session, "job_status")
    assert not {job["job_id"] for job in listed["jobs"]} & {runs, over}
    (line,) = listed["jobs_of_others"]
    assert runs in line and line.startswith("python") and "of another agent" in line
    for tool in ("job_status", "job_wait", "job_promote"):
        for job_id in others:
            told = await _job(session, tool, job_id=job_id)
            assert "of another agent" in told["message"]
            assert not {"output", "error", "promoted"} & set(told)
            assert "the answer" not in str(told)


async def _is_out(computer, address, sign_in=None):
    """Whether an agent gets nowhere; a sign-in is sent back without a code."""
    with pytest.raises(BaseException) as failed:
        async with computer.agent(address, sign_in) as session:
            await _reads(session)
    refused = (_Out, httpx.HTTPStatusError, ProtocolError)
    return isinstance(failed.value, refused) or failed.group_contains(refused)


async def test_agents_come_in_work_are_removed_and_find_kt_again(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    (project / "notes.txt").write_text("from this computer")
    first, claude = _Computer(tmp_path), _Keeps()
    async with first.on() as computer:
        await computer.ask("POST", "/ways/ngrok/setup", {"key": "2abcDEF_" * 5})
        chosen = await computer.ask("POST", "/agents/folders", {"path": str(project)})
        assert [f["id"] for f in chosen["agents"]["folders"]] == ["project"]
        await computer.ask("POST", "/agents/folders", {"path": "Z:/no"}, status=400)
        address = await computer.open_for_agents("ngrok")
        # The user's own devices were not let in with the agents.
        status = await computer.ask("GET", "")
        assert (status["state"], status["code"]) == ("closed", None)
        assert (
            await got_in(computer.internet, address.removesuffix("/agents/mcp")) == []
        )

        # It signs in, is allowed once, and works in the folder.
        assert await _is_out(
            computer, address, computer.signs_in(address, _Keeps(), allow=False)
        )
        assert (await computer.agents())["agents"] == []
        async with computer.agent(address, computer.signs_in(address, claude)) as one:
            assert "from this computer" in await _reads(one)
            new = {"path": "new.txt", "content": "by Claude", "workspace_id": "project"}
            await one.call_tool("write", new)
            names = {tool.name for tool in (await one.list_tools()).tools}
            assert "bash" in names and not {n for n in names if n.startswith("kt_")}
        assert (project / "new.txt").read_text() == "by Claude"
        (row,) = (await computer.agents())["agents"]
        assert [c["tool"] for c in row["calls"]] == ["write", "read"]
        assert row["calls"][0]["about"] == "new.txt"

        # Its token opens nothing but the tools, and its address opens no KT.
        token = {"Authorization": f"Bearer {claude.tokens.access_token}"}
        async with computer.browser() as browser:
            kt = address.replace("/agents/mcp", "/api/sessions/active")
            assert (await browser.get(kt, headers=token)).status_code == 401

        # The user lets it manage KT as well, and takes that back.
        change = f"/agents/{row['id']}"
        await computer.ask("PATCH", change, {"manage": True})
        async with computer.agent(address, computer.signs_in(address, claude)) as one:
            looked = await one.call_tool("kt_look", {})
            assert not looked.isError, looked.content
            row = (await asyncio.to_thread(computer.page.get, "/api/symbionts")).json()
            (seated,) = row["symbionts"]
            assert seated["name"] == "Claude"
            say = f"/api/symbionts/{seated['id']}/messages"
            await asyncio.to_thread(
                computer.page.post, say, json={"text": "please tidy up"}
            )
            news = await one.call_tool("kt_news", {})
            assert "please tidy up" in news.content[0].text
            # It is in no folder of this computer, so what it is given comes along.
            picture = {"url": f"data:image/png;base64,{PNG}"}
            held = {"name": "a.txt", "content": "birds"}
            files = [{"type": "image_url", "image_url": picture}]
            files.append({"type": "file", "file": held})
            await asyncio.to_thread(computer.page.post, say, json={"files": files})
            _, shown, text = (await one.call_tool("kt_news", {})).content
            assert (shown.data, text.resource.text) == (PNG, "birds")
            assert (await one.call_tool("kt_news", {})).content[
                0
            ].text == "Nothing new."
            await computer.ask("PATCH", change, {"manage": False})
            assert (await one.call_tool("kt_look", {})).isError

        # It gets a screen of its own in the place the user chose.
        place = FakePlace("desk.one")
        monkeypatch.setitem(known._PLACES, place.id, place)
        save_settings({"places": [place.id]})
        async with computer.agent(address, computer.signs_in(address, claude)) as one:
            assert (await one.call_tool("computer_look", {})).isError
            await computer.ask("PATCH", change, {"screen": True})
            names = {tool.name for tool in (await one.list_tools()).tools}
            assert {"computer_look", "computer_do"} <= names
            seen = await one.call_tool("computer_look", {})
            assert [part.type for part in seen.content].count("image") == 1
            assert len(place.running) == 1
            await computer.ask("PATCH", change, {"screen": False})
            assert not place.running
            assert (await one.call_tool("computer_look", {})).isError

        # One that cannot sign in gets an address of its own.
        key = await computer.ask("POST", "/agents/keys", {"name": "Script"})
        assert key["address"].startswith(f"{address}/")
        async with computer.agent(key["address"]) as script:
            assert "by Claude" in await _reads(script, "new.txt")

    # After a restart everything is there again, and nobody is asked anything.
    second = _Computer(tmp_path)
    async with second.on() as computer:
        assert await computer.until(_open_address) == address
        async with computer.agent(address, computer.signs_in(address, claude)) as one:
            assert "from this computer" in await _reads(one)
        async with computer.agent(key["address"]) as script:
            assert "by Claude" in await _reads(script, "new.txt")
        assert computer.asked == 0

        # Removed: out at once with the command it left running, and in again only
        # through a new answer. What another agent started goes on.
        async with computer.agent(address, computer.signs_in(address, claude)) as one:
            its = await _starts_beating(one, project, "claude.txt")
            says = {"code": "print('the answer')", "workspace_id": "project"}
            await one.call_tool("python", says)
            jobs = (await _job(one, "job_status"))["jobs"][-2:]
            assert [job["state"] for job in jobs] == ["running", "done"]
            assert "the answer" in jobs[1]["output"]
            jobs = [job["job_id"] for job in jobs]
        async with computer.agent(key["address"]) as script:
            await _sees_only_that_others_work(script, jobs)
            other = await _starts_beating(script, project, "script.txt")
        rows = {a["name"]: a for a in (await computer.agents())["agents"]}
        await computer.ask("DELETE", f"/agents/{rows['Claude']['id']}")
        ended, goes_on = its.stat().st_size, other.stat().st_size
        await wait_until(lambda: other.stat().st_size > goes_on + 20)
        assert its.stat().st_size == ended
        refused = computer.signs_in(address, claude, allow=False)
        assert await _is_out(computer, address, refused)
        assert computer.asked == 1
        async with computer.agent(key["address"]) as script:
            assert "by Claude" in await _reads(script, "new.txt")
            # Nothing is left of the other one's jobs, and its own are all there.
            listed = await _job(script, "job_status")
            assert "jobs_of_others" not in listed
            assert "running" in [job["state"] for job in listed["jobs"]]
            for job_id in jobs:
                asked = {"job_id": job_id, "workspace_id": "project"}
                assert (await script.call_tool("job_status", asked)).isError
            # What is in the way may be stopped by whoever it stands in the way of.
            (busy,) = [j["job_id"] for j in listed["jobs"] if j["state"] == "running"]
            new = await computer.ask("POST", "/agents/keys", {"name": "Helper"})
            async with computer.agent(new["address"]) as helper:
                await _job(helper, "job_cancel", job_id=busy)
            await _job(script, "job_wait", job_id=busy)
            stopped = await _job(script, "job_status", job_id=busy)
            assert stopped["state"] == "cancelled"
            await computer.ask("DELETE", f"/agents/{new['id']}")
        await computer.ask("DELETE", f"/agents/{key['id']}")
        assert await _is_out(computer, key["address"])

        # The user's phone and the agents share the address; closing for one of them
        # leaves the other alone.
        cookies = await _phone_gets_in(computer)
        assert (
            await got_in(computer.internet, address.removesuffix("/agents/mcp")) == []
        )
        async with computer.agent(address, computer.signs_in(address, claude)) as one:
            assert "from this computer" in await _reads(one)
        await computer.ask("POST", "/close")
        async with computer.browser() as phone:
            kt = address.replace("/agents/mcp", "/api/sessions/active")
            assert (await phone.get(kt, headers={"Cookie": cookies})).status_code == 401
        async with computer.agent(address, computer.signs_in(address, claude)) as one:
            assert "from this computer" in await _reads(one)
        await computer.ask("POST", "/agents/close")
        with pytest.raises(httpx.ConnectError):
            async with computer.browser() as browser:
                await browser.get(address)

        # An address that is gone for good closes by itself, and what an agent left
        # running ends as when the user closes it.
        computer.remote._timing = Timing(again=0.1)
        assert await computer.open_for_agents("ngrok") == address
        async with computer.agent(address, computer.signs_in(address, claude)) as one:
            its = await _starts_beating(one, project, "last.txt")
        computer.installed.clear()
        (computer.fake / "end").touch()
        await computer.until(lambda status: status["agents"]["state"] == "closed")
        ended = its.stat().st_size
        await asyncio.sleep(0.3)
        assert its.stat().st_size == ended


async def _phone_gets_in(computer):
    """Open the same address for a phone, pair it, and look at KT with it; its cookies."""
    await computer.ask("POST", "/open", {"way": "ngrok"})
    code = await computer.until(lambda status: status["code"])
    site, _, value = code["link"].partition("/#pair=")
    async with computer.browser() as phone:
        started = await phone.post(f"{site}/pair/start", json={"code": value})
        asks = (await computer.ask("GET", ""))["request"]["id"]
        await computer.ask("POST", f"/requests/{asks}", {"allow": True})
        ticket = {"ticket": started.json()["ticket"]}
        await phone.post(f"{site}/pair/wait", json=ticket)
        seen = await phone.get(f"{site}/api/sessions/active")
        agents = await phone.get(f"{site}{BASE}")
        assert seen.status_code == 200
        assert agents.json()["agents"]["state"] == "open"
        return "; ".join(f"{c.name}={c.value}" for c in phone.cookies.jar)


async def test_a_temporary_address_takes_its_agents_along(tmp_path):
    """Its next address is another one, so whoever was allowed there is forgotten."""
    kt = _Computer(tmp_path)
    async with kt.on() as computer:
        address = await computer.open_for_agents("cloudflare_quick")
        async with computer.agent(address, computer.signs_in(address, _Keeps())) as one:
            assert not (await one.call_tool("workspaces", {})).isError
        await computer.ask("POST", "/agents/keys", {"name": "Script"})
        closed = await computer.ask("POST", "/agents/close")
        assert closed["agents"]["state"] == "closed"
        assert closed["agents"]["agents"] == []
        kept = json.loads((computer.remote.folder / "agents.json").read_text())
        assert kept["agents"] == []
        assert not about(computer.fake).get("running", False)


async def test_chatgpt_comes_through_openais_tunnel(tmp_path, monkeypatch):
    """wrong values are said, a refused key and a silent program too → open: ChatGPT is
    in without a question, works in the folder, and its key is shown nowhere → OpenAI
    goes away and comes back → a restart opens it again → removed, the program ends →
    Open lets it in anew."""
    monkeypatch.setenv("OPENAI_API_KEY", "another-key")
    monkeypatch.setattr(openai, "_LATER_SECONDS", 0.2)
    fake = tmp_path / "with space"
    program = str(fake_tunnel_client.launcher(fake))
    project = tmp_path / "project"
    project.mkdir()
    (project / "notes.txt").write_text("water the plants")
    tunnel, setup = "tunnel_" + "0123456789abcdef" * 2, "/ways/openai/setup"
    good = {"name": tunnel, "key": fake_tunnel_client.KEY, "program": f'"{program}"'}
    answers = fake / "openai-answers.json"

    async def calls(tool, **arguments):
        params = {"name": tool, "arguments": arguments}
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}
        way = computer.remote._ways["openai"]
        pages = (way._folder / "client-url").read_text()
        async with httpx.AsyncClient(trust_env=False, timeout=60) as chatgpt:
            answer = await chatgpt.post(f"{pages}/ask", json=body)
        return answer.json()["result"]

    async def opens():
        await computer.ask("POST", "/agents/open", {"way": "openai"})
        return await computer.until(
            lambda status: status["agents"]["state"] in ("open", "closed")
            and status["agents"]
        )

    async with _Computer(tmp_path).on() as computer:
        for wrong, reason in (
            ({"name": "my-tunnel"}, "tunnel_id_invalid"),
            ({"key": "two words"}, "openai_key_invalid"),
            ({"program": str(tmp_path / "nothing")}, "program_not_found"),
        ):
            said = await computer.ask("POST", setup, {**good, **wrong}, 409)
            assert reason in json.dumps(said)
        shown = await computer.ask("POST", setup, good)
        assert fake_tunnel_client.KEY not in json.dumps(shown)
        await computer.ask("POST", "/agents/folders", {"path": str(project)})
        # Phones have nothing to look for in a tunnel of OpenAI.
        await computer.ask("POST", "/open", {"way": "openai"}, 409)

        answers.write_text(json.dumps({"http_status": 401}))
        closed = await opens()
        assert (closed["reason"], closed["reason_detail"]) == (
            "openai_refused",
            "HTTP 401",
        )
        assert closed["agents"] == []

        answers.unlink()
        # Like a program that macOS holds back until somebody allows it.
        (fake / "says-nothing").touch()
        with monkeypatch.context() as short:
            short.setattr(openai, "ANSWER_SECONDS", 1)
            assert (await opens())["reason"] == "tunnel_client_silent"
        (fake / "says-nothing").unlink()

        there = await opens()
        assert there["address"] == tunnel and not there["seconds_expected"]
        (row,) = there["agents"]
        assert row["name"] == "ChatGPT" and row["is_here"] and not row["has_key"]
        await computer.ask("POST", "/agents/keys", {"name": "Script"}, 409)
        await computer.ask("GET", f"/agents/{row['id']}/address", status=404)
        said = await calls("read", workspace_id="project", path="notes.txt")
        assert "water the plants" in json.dumps(said)
        secret = computer.remote._ways["openai"].setup.secret()
        seen = json.loads((fake / "client-seen.json").read_text())
        assert secret not in seen["env"]["MCP_SERVER_URL"] + " ".join(seen["argv"])
        assert "another-key" not in json.dumps(seen["env"])
        status = await computer.ask("GET", "")
        assert secret not in json.dumps(status)
        assert status["agents"]["agents"][0]["calls"][0]["tool"] == "read"

        answers.write_text(json.dumps({"failure_category": "network_error"}))
        await computer.until(lambda s: s["agents"]["state"] == "waiting")
        answers.unlink()
        await computer.until(lambda s: s["agents"]["state"] == "open")

    again = _Computer(tmp_path)
    async with again.on() as computer:
        await computer.until(lambda s: s["agents"]["state"] == "open")
        said = await calls("read", workspace_id="project", path="notes.txt")
        assert "water the plants" in json.dumps(said)
        pages = (computer.remote._ways["openai"]._folder / "client-url").read_text()
        after = await computer.ask("DELETE", f"/agents/{row['id']}")
        assert after["agents"]["state"] == "closed" and not after["agents"]["agents"]
        with pytest.raises(httpx.TransportError):
            httpx.get(f"{pages}/readyz", trust_env=False)

        (anew,) = (await opens())["agents"]
        assert anew["id"] != row["id"]
        assert "water" in json.dumps(
            await calls("read", workspace_id="project", path="notes.txt")
        )
