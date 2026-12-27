"""An MCP server as people use one: pasted from its README while a creature runs."""

import json
import re
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.identity import mcp as routes
from kohakuterrarium.api.routes.sessions_v2.creatures import modules, servers
from kohakuterrarium.core.config.load import build_agent_config
from kohakuterrarium.studio.identity.mcp.servers import save_servers
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

from tests.helpers.network import odd_mcp_server
from tests.helpers.waiting import wait_until

PROGRAM = Path(odd_mcp_server.__file__)
SECRET = "key-of-the-odd-server"


def _settings() -> TestClient:
    app = FastAPI()
    app.state.lab_mode = "standalone"
    app.include_router(routes.router)
    app.dependency_overrides[get_service] = lambda: None
    return TestClient(app)


def _call(tool: str, **args):
    calls = [("mcp_call", {"server": "odd", "tool": tool, "args": args})]
    return ScriptEntry(calls=calls)


def _last_results(llm: ScriptedLLM, request: int = -1) -> list[dict]:
    """What the model was told at the last request after its own last words."""
    asked = llm.call_log[request]
    last = max(at for at, one in enumerate(asked) if one["role"] == "assistant")
    return asked[last + 1 :]


async def test_a_pasted_server_with_bad_manners_is_used_by_a_running_creature(tmp_path):
    """no server yet → pasted, a blank filled in, tried → the next message has it: found
    by a sentence, a picture, a long answer kept whole, its folder → it dies and says
    why → comes back → offers one more tool → removed; its key is in no session file."""
    settings = _settings()
    folder, home = tmp_path / "creature", tmp_path / "sessions"
    work = tmp_path / "work"
    for one in (folder, work):
        one.mkdir()
    find = {"query": "how do I send an invoice to customers?"}
    script = [
        ScriptEntry("hello"),
        ScriptEntry(calls=[("mcp_list", find)]),
        _call("picture"),
        _call("long"),
        _call("where"),
        _call("die"),
        _call("thing_77"),
        _call("grow"),
        ScriptEntry("done"),
        _call("grown"),
        ScriptEntry("done"),
        ScriptEntry("bye"),
    ]
    llm = ScriptedLLM(script)
    config = build_agent_config({"name": "clerk", "system_prompt": "Work."}, folder)
    async with Terrarium(session_dir=home) as engine:
        clerk = await engine.add_creature(config, io="headless", llm=llm, pwd=work)
        manager = clerk.agent._mcp_manager
        await clerk.agent.run("hi")
        assert "mcp_call" not in llm.tool_log[-1]

        entry = {"command": sys.executable, "args": [str(PROGRAM), "needs-folder"]}
        entry["env"] = {"ODD_KEY": "<your key>"}
        pasted = json.dumps({"mcpServers": {"odd": entry}})
        read = settings.post("/mcp/read", json={"text": pasted}).json()
        [server], [blank] = read["servers"], read["blanks"]
        assert blank["secret"]
        server[blank["field"]][blank["key"]] = SECRET
        assert settings.post("/mcp", json=server).status_code == 200
        tried = settings.post("/mcp/odd/test").json()
        assert tried["ok"] and tried["tool_count"] == 84, tried

        await clerk.agent.run("send the invoice")
        said = json.dumps(llm.call_log[-1], ensure_ascii=False)
        assert "make_invoice" in said and odd_mcp_server.PICTURE in said
        assert odd_mcp_server.LAST_WORDS in said
        assert "did thing_77" in said, "a server that ended starts again"
        assert work.name in said
        assert len(said) < len(odd_mcp_server.LONG)
        [kept] = re.findall(r"All of it is in ([^:]+(?::/[^:]+)?): ", said)
        assert Path(kept).read_text("utf-8") == odd_mcp_server.LONG

        await wait_until(
            lambda: "grown" in {t["name"] for t in manager.get_server_tools("odd")},
            what="the tool that came later",
        )
        await clerk.agent.run("use the new one")
        assert "did grown" in json.dumps(_last_results(llm))

        assert settings.delete("/mcp/odd").status_code == 200
        await clerk.agent.run("and now?")
        assert manager.list_servers() == []
    files = [p for p in home.rglob("*") if p.is_file()]
    assert files
    assert not [p.name for p in files if SECRET.encode() in p.read_bytes()]


class _Page:
    """The settings of the creatures of an engine, as the page asks for them."""

    def __init__(self, engine: Terrarium):
        app = FastAPI()
        app.include_router(modules.router)
        app.include_router(servers.router)
        service = LocalTerrariumService(engine)
        app.dependency_overrides[get_service] = lambda: service
        self._engine = engine
        self._client = AsyncClient(transport=ASGITransport(app), base_url="http://kt")

    def creature(self, name: str):
        [found] = [c for c in self._engine.list_creatures() if c.name == name]
        return found

    async def ask(self, method: str, name: str, path: str, **body) -> tuple[int, dict]:
        creature = self.creature(name)
        at = f"/{creature.graph_id}/creatures/{creature.creature_id}/{path}"
        answer = await self._client.request(method, at, json=body or None)
        return answer.status_code, answer.json()

    async def servers(self, name: str) -> dict[str, tuple]:
        _, there = await self.ask("GET", name, "modules")
        return {
            one["name"]: (one["source"], one["status"], len(one["tools"]))
            for one in there["modules"]
            if one["type"] == "mcp"
        }

    async def switch(self, name: str, server: str, enabled: bool) -> None:
        path = f"modules/mcp/{server}/toggle"
        assert (await self.ask("POST", name, path, enabled=enabled))[0] == 200


async def test_one_creature_has_other_servers_than_the_rest_of_its_team(tmp_path):
    """a server for everyone → off for the clerk, whose helper has lost it too, not for
    the porter → one with a key added to the clerk alone, first with a program that is
    not there → the session is opened again: the same → on again, the added one removed.
    """
    program = {"command": sys.executable, "args": [str(PROGRAM)]}
    save_servers([{"name": "odd", "transport": "stdio", **program}])
    home, ALL = tmp_path / "sessions", 84
    ask_odd = ("mcp_call", {"server": "odd", "tool": "thing_01", "args": {}})
    helper = {
        "name": "helper",
        "type": "custom",
        "system_prompt": "Help.",
        "tools": ["mcp_call"],
    }
    llm = ScriptedLLM(
        [
            ScriptEntry(calls=[ask_odd]),
            ScriptEntry("done"),
            ScriptEntry(calls=[ask_odd]),
            ScriptEntry("gone"),
            ScriptEntry(calls=[("helper", {"task": "x", "run_in_background": False})]),
            ScriptEntry(calls=[ask_odd]),
            ScriptEntry("helped"),
            ScriptEntry("ok"),
        ]
    )
    clerk = {"name": "clerk", "system_prompt": "Work.", "subagents": [helper]}
    porter = {"name": "porter", "system_prompt": "Carry."}
    async with Terrarium(session_dir=home) as engine:
        page = _Page(engine)
        one = await engine.add_creature(
            build_agent_config(clerk, tmp_path), io="headless", llm=llm, pwd=tmp_path
        )
        other = await engine.add_creature(
            build_agent_config(porter, tmp_path),
            io="headless",
            llm=ScriptedLLM(["hello"]),
            pwd=tmp_path,
            graph=one.graph_id,
        )
        await one.agent.run("use the odd one")
        await other.agent.run("hi")
        assert "did thing_01" in json.dumps(_last_results(llm))
        assert await page.servers("clerk") == {"odd": ("everyone", "connected", ALL)}

        await page.switch("clerk", "odd", False)
        assert await page.servers("clerk") == {"odd": ("everyone", "off", 0)}
        assert await page.servers("porter") == {"odd": ("everyone", "connected", ALL)}
        await one.agent.run("use it again")
        assert "did thing_01" not in json.dumps(_last_results(llm))

        pasted = json.dumps({"mcpServers": {"mine": program | {"command": "no-such"}}})
        _, read = await page.ask("POST", "clerk", "mcp/read", text=pasted)
        [server] = read["servers"]
        status, _ = await page.ask("POST", "clerk", "mcp", servers=[server])
        assert status == 200
        await wait_until(
            lambda: one.agent.mcp_inventory()[1]["status"] == "failed",
            what="the server that cannot start",
        )
        assert "no-such" in one.agent.mcp_inventory()[1]["error"]
        server |= {"command": sys.executable, "env": {"ODD_KEY": SECRET}}
        await page.ask("POST", "clerk", "mcp", servers=[server])
        await one.agent.run("have the helper use it")
        [said] = _last_results(llm, -2)
        assert "not connected: odd" in said["content"]
        mine = ("session", "connected", ALL)
        assert await page.servers("clerk") == {
            "odd": ("everyone", "off", 0),
            "mine": mine,
        }
        assert list(await page.servers("porter")) == ["odd"]
        status, said = await page.ask("DELETE", "clerk", "mcp/odd")
        assert status == 404, said

    [path] = home.glob("*.kohakutr")
    assert SECRET.encode() not in path.read_bytes()
    async with await Terrarium.resume(str(path), io="headless") as engine:
        page = _Page(engine)
        one = page.creature("clerk")
        await one.agent.run("hi")
        assert await page.servers("clerk") == {
            "odd": ("everyone", "off", 0),
            "mine": mine,
        }
        assert SECRET in json.dumps(one.agent.config.mcp_servers)
        await page.switch("clerk", "odd", True)
        assert (await page.ask("DELETE", "clerk", "mcp/mine"))[0] == 200
        await one.agent.run("hi")
        assert await page.servers("clerk") == {"odd": ("everyone", "connected", ALL)}
        ask, cid = LocalTerrariumService(engine).execute_command, one.creature_id
        await ask(cid, "module", "disable mcp/odd")
        assert await page.servers("clerk") == {"odd": ("everyone", "off", 0)}
        assert "○ odd" in str(await ask(cid, "module", "list mcp"))
