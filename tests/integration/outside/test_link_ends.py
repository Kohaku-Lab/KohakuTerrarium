"""Integration: every way the visit of an agent outside KT ends, and how it goes on.

The server, the engine, the session files and ``kt-link`` are the real ones; the program
of the agent is a process that only runs or has ended. The models are scripted.
"""

import asyncio
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
import uvicorn
from websockets.asyncio.client import connect

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from tests.helpers.managers.outside_agent import Machine
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(120)


def _config(name: str, folder: Path) -> AgentConfig:
    return AgentConfig(
        name=name,
        model="scripted",
        system_prompt="x",
        agent_path=folder,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        include_hints_in_prompt=False,
    )


class _Kt:
    """A KT server that can be started again at the same address."""

    def __init__(self, folder: Path) -> None:
        self.folder, self.sessions, self.port = folder, folder / "sessions", 0

    async def start(self, *saved: str) -> None:
        """Serve the sessions of these names, or none yet."""
        self.engine = Terrarium(session_dir=str(self.sessions))
        service = LocalTerrariumService(self.engine)
        for name in saved:
            await resume_session(service, self.sessions / f"{name}.kohakutr")
        set_service(service)
        self._server = uvicorn.Server(
            uvicorn.Config(
                create_app(),
                host="127.0.0.1",
                port=self.port,
                log_level="critical",
                timeout_graceful_shutdown=1,
            )
        )
        self._serving = asyncio.create_task(self._server.serve())
        await wait_until(lambda: self._server.started)
        self.port = self._server.servers[0].sockets[0].getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}"

    async def stop(self) -> None:
        self._server.should_exit = True
        await self._serving
        await self.engine.shutdown()
        set_service(None)

    async def restart(self, *saved: str) -> None:
        await self.stop()
        await self.start(*saved)

    async def ask(self, method: str, path: str, **body) -> dict:
        async with httpx.AsyncClient(base_url=self.url, timeout=30) as http:
            answer = await http.request(
                method, f"/api/sessions{path}", json=body or None
            )
        assert answer.status_code == 200, answer.text
        return answer.json()

    async def session(self, *names: str) -> str:
        """A session of these creatures; its id."""
        first, *others = [_config(name, self.folder) for name in names]
        lead = await self.engine.add_creature(first, pwd=str(self.folder))
        for config in others:
            await self.engine.add_creature(
                config, pwd=str(self.folder), graph=lead.graph_id
            )
        return lead.graph_id

    async def open(self) -> dict:
        """The one session that is open, as the list of the page has it."""
        [row] = await self.ask("GET", "/open?running=true")
        return row

    async def guest(self) -> dict:
        """What the page knows of the one agent that holds a key."""
        [guest] = (
            await self.ask("GET", f"/{(await self.open())['runtime_id']}/guests")
        )["guests"]
        return guest

    async def hears(self) -> None:
        """Come back when the page says that the guest waits for messages."""
        for _ in range(300):
            if (await self.guest()).get("waiting"):
                return
            await asyncio.sleep(0.1)
        raise AssertionError("it does not wait")

    async def answer(self, text: str) -> None:
        """The user answers the one open question in the chat of the guest."""
        row, guest = await self.open(), await self.guest()
        [asked] = row["questions"]
        path = f"/ws/sessions/{row['runtime_id']}/creatures/{guest['guest_id']}/chat"
        async with connect(self.url.replace("http", "ws") + path) as page:
            reply = {"type": "ui_reply", "event_id": asked["id"], "action_id": "submit"}
            await page.send(json.dumps({**reply, "values": {"text": text}}))
            ack = {}
            while ack.get("type") != "ui_reply_ack":
                ack = json.loads(await asyncio.wait_for(page.recv(), 30))
        assert ack["status"] == "accepted"


def _program() -> subprocess.Popen:
    """A Claude Code that is open until it is killed."""
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])


async def test_every_end_of_a_visit(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    kt = _Kt(tmp_path)
    await kt.start()
    agent, elsewhere = Machine(tmp_path / "agent"), Machine(tmp_path / "elsewhere")
    first, second = _program(), _program()
    try:
        large = await kt.session("ada", "bob", "cleo")
        small = await kt.session("dora")
        settings = agent.is_claude("talk-1")
        settings.parent.mkdir()
        agent.env["CLAUDE_PID"] = str(first.pid)
        made = await kt.ask("POST", f"/{small}/guests/invitations", at=kt.url)
        [line] = re.findall(r"kt-link (join .*)$", made["text"], re.MULTILINE)
        code, said = await agent.run(*line.split(), "--name", "claude")
        assert code == 0 and "You are claude in" in said
        chat = f"/{small}/creatures/{made['guest_id']}/chat"

        # Two agents with one line: the second is told what to do, on both machines.
        code, said = await elsewhere.run(*line.split())
        assert code == 1 and "used already" in said and "ask the user" in said
        agent.is_claude("talk-2")
        agent.env["CLAUDE_PID"] = str(second.pid)
        code, said = await agent.run(*line.split())
        assert code == 1 and "used already" in said and "--as claude who" in said

        # The first is closed in the middle of its work, and an hour later the user gives
        # the old line to a new conversation: it goes on in the seat, misses nothing and
        # hears what the work was.
        await kt.ask("POST", chat, message="Sort my photos by year." + " More." * 200)
        assert "Sort my photos" in (await agent.run("wait", "--for", "0"))[1]
        assert (await agent.run("send", "user", "2025 is done, 2026 comes next."))[
            0
        ] == 0
        first.kill()
        first.wait()
        await kt.ask("POST", chat, message="are you there?")
        [row] = (await kt.ask("GET", f"/{small}/guests"))["guests"]
        assert row["here"] and not row["waiting"] and row["unheard"]
        code, said = await agent.run(*line.split())
        assert code == 0 and "You were here before" in said
        assert "You are claude in" in said and "(normal)" in said
        assert len(json.loads(settings.read_text())["hooks"]["Stop"]) == 1
        told, news = said.split("What came meanwhile:")
        assert "are you there?" in news and "are you there?" not in told
        order = [
            told.index(one) for one in ("Sort my photos", "2025 is done", "talk-1")
        ]
        assert order == sorted(order) and told.count("More.") < 200
        assert "Sort my photos" not in news
        assert (await agent.run("wait", "--for", "0"))[1] == "No new messages.\n"

        # It asks and is closed; its session becomes part of another one under it.
        assert (await agent.run("ask", "user", "Which colour?"))[0] == 0
        asked_at = time.time()
        dora = kt.engine.get_graph(small).resident_ids[0]
        ada = kt.engine.get_graph(large).resident_ids[0]
        before = Path(kt.engine._session_stores[small].path).name
        await kt.engine.connect(ada, dora, channel="plans")
        name = (await kt.open())["saved_name"]
        assert not before.startswith(name)

        # KT restarts: its question stands there before it is back, and can be answered.
        await kt.restart(name)
        assert [q["text"] for q in (await kt.open())["questions"]] == ["Which colour?"]
        row = await kt.guest()
        assert row["here"] and not row["waiting"]
        assert abs(row["deaf_since"] - asked_at) < 30
        await kt.answer("take blue")
        assert (await kt.open())["questions"] == []
        assert "take blue" in (await agent.run("wait", "--for", "30"))[1]

        # Asking nothing it is only away after a restart; it finds the merged session, of
        # which its key does not know the name, and waits on through the next restart.
        # The page that shows it hears that it listens.
        shown = f"guests:{(await kt.open())['runtime_id']}"
        async with connect(kt.url.replace("http", "ws") + "/ws/changes") as page:
            await page.send(json.dumps({"watch": [shown]}))
            assert json.loads(await page.recv())["type"] == "watching"
            waiting = asyncio.create_task(agent.run("wait"))
            told = json.loads(await asyncio.wait_for(page.recv(), 30))
            assert (told["type"], told["kinds"]) == ("changed", [shown])
        await kt.hears()
        await kt.restart(name)
        await kt.hears()
        row = await kt.open()
        await kt.ask(
            "POST",
            f"/{row['runtime_id']}/creatures/{made['guest_id']}/chat",
            message="still there?",
        )
        code, said = await waiting
        assert code == 0 and "still there?" in said
        assert "\nada  " in (await agent.run("who"))[1]

        # A copy of the session that goes again takes nothing from the original.
        async with httpx.AsyncClient(base_url=kt.url, timeout=30) as http:
            whole = await http.get(f"/api/sessions/{name}/file", params={"whole": True})
            copy = await http.post("/api/sessions/import", content=whole.content)
        await kt.ask("DELETE", f"/{copy.json()['name']}")
        assert "\nada  " in (await agent.run("who"))[1]

        # Closed, the session only waits for the user; deleted, the visit is over, also
        # when the session comes back: nobody sits in it, and nobody asks.
        assert (await agent.run("ask", "user", "Which size?"))[0] == 0
        await kt.ask("DELETE", f"/active/{row['runtime_id']}")
        code, said = await agent.run("who")
        assert code == 1 and "not open now" in said
        code, said = await agent.run(*line.split())
        assert code == 0 and said.count("not open now") == 1
        assert said.index("You are claude in") < said.index("not open now")
        waiting = asyncio.create_task(agent.run("wait"))
        links = Path(agent.env["KT_LINK_HOME"])
        await wait_until(lambda: any(links.glob("claude.*.wait")), timeout=30)
        deleted = await kt.ask("DELETE", f"/{name}")
        code, said = await waiting
        assert code == 1 and "the session is gone" in said and "Stop your work" in said
        assert not settings.exists() and not (links / "claude.json").exists()
        assert (await agent.run(*line.split()))[0] == 1
        await kt.ask("POST", "/deleted/restore", ids=[deleted["aside"]])
        await kt.ask("POST", f"/{name}/resume")
        row = await kt.open()
        assert row["questions"] == []
        listed = await kt.ask("GET", f"/{row['runtime_id']}/guests")
        assert (listed["guests"], listed["invitations"]) == ([], [])
        assert (await agent.run(*line.split()))[0] == 1
    finally:
        for program in (first, second):
            program.kill()
            program.wait()
        await kt.stop()
        close_session_index()
