"""An MCP server as people use one: pasted from its README while a creature runs."""

import json
import re
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.identity import mcp as routes
from kohakuterrarium.core.config.load import build_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.studio.identity.mcp.servers import load_servers, save_servers
from kohakuterrarium.studio.node.project_servers import follow_projects
from kohakuterrarium.studio.persistence.projects.store import (
    projects_path,
    records_in,
)
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.creature.servers import ServersOf
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

from kohakuterrarium.utils.config_dir import saved_sessions_dir
from tests.helpers.machines.host_and_worker import host_and_worker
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
        app = create_app()
        service = LocalTerrariumService(engine)
        app.dependency_overrides[get_service] = lambda: service
        self._engine = engine
        self._client = AsyncClient(transport=ASGITransport(app), base_url="http://kt")

    def creature(self, name: str):
        [found] = [c for c in self._engine.list_creatures() if c.name == name]
        return found

    async def ask(self, method: str, name: str, path: str, **body) -> tuple[int, dict]:
        creature = self.creature(name)
        at = (
            f"/api/sessions/{creature.graph_id}/creatures/{creature.creature_id}/{path}"
        )
        answer = await self._client.request(method, at, json=body or None)
        return answer.status_code, answer.json()

    async def post(self, path: str, body: dict) -> dict:
        answer = await self._client.post(path, json=body)
        assert answer.is_success, answer.text
        return answer.json()

    async def put(self, path: str, body: dict) -> None:
        answer = await self._client.put(path, json=body)
        assert answer.is_success, answer.text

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
    not there, and one for the whole session → the session is opened again: the same →
    on again, the added ones removed.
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
        mine = ("creature", "connected", ALL)
        assert await page.servers("clerk") == {
            "odd": ("everyone", "off", 0),
            "mine": mine,
        }
        assert list(await page.servers("porter")) == ["odd"]
        both = {"servers": [server | {"name": "both"}], "whose": "session"}
        assert (await page.ask("POST", "clerk", "mcp", **both))[0] == 200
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
            "both": ("session", "connected", ALL),
            "mine": mine,
        }
        assert (await page.servers("porter"))["both"][0] == "session"
        assert (await page.ask("DELETE", "porter", "mcp/both?whose=session"))[0] == 200
        assert "both" not in await page.servers("clerk")
        assert SECRET in json.dumps(one.agent.config.mcp_servers)
        await page.switch("clerk", "odd", True)
        assert (await page.ask("DELETE", "clerk", "mcp/mine"))[0] == 200
        await one.agent.run("hi")
        assert await page.servers("clerk") == {"odd": ("everyone", "connected", ALL)}
        ask, cid = LocalTerrariumService(engine).execute_command, one.creature_id
        await ask(cid, "module", "disable mcp/odd")
        assert await page.servers("clerk") == {"odd": ("everyone", "off", 0)}
        assert "○ odd" in str(await ask(cid, "module", "list mcp"))


async def test_a_server_is_for_a_creature_a_session_a_project_or_everybody(tmp_path):
    """added for the session: the other one has it, and one that comes later; both have it
    after the session was split → moved to the project: a session in a folder of that
    project has it, one elsewhere has not, also after it moved there; a fork has what the
    session has → off for the project, on again → moved to everybody → back to the
    creature alone → two sessions with other servers of one name are joined: that of the
    one that takes the other in stays, the creature of the other keeps its own."""
    work, elsewhere = tmp_path / "work", tmp_path / "elsewhere"
    for folder in (work / "deep", elsewhere):
        folder.mkdir(parents=True)
    program = {"command": sys.executable, "args": [str(PROGRAM)]}
    ours = {"name": "ours", **program, "env": {"ODD_KEY": SECRET}}
    home = saved_sessions_dir()
    async with follow_projects(Terrarium(session_dir=home)) as engine:
        page = _Page(engine)

        async def fork_of(name: str) -> dict[str, tuple]:
            """The servers of that creature in a fork of its session."""
            store = Path(page.creature(name).agent.session_store.path)
            at = f"/api/sessions/{store.name.split('.kohakutr')[0]}/fork"
            made = await page.post(at, {"at_turn": 1})
            async with await Terrarium.resume(made["path"], io="headless") as other:
                return await _Page(other).servers(name)

        async def join(name: str, folder: Path, **about):
            config = build_agent_config({"name": name, "system_prompt": "."}, folder)
            return await engine.add_creature(
                config, llm=ScriptedLLM(["ok"] * 9), io="headless", pwd=folder, **about
            )

        async def whose(name: str, server: str = "ours") -> str | None:
            """Whence it has the server at its next turn."""
            await page.creature(name).agent.run("hi")
            there = await page.servers(name)
            return there[server][0] if server in there else None

        async def move(name: str, of: str, to: str) -> None:
            body = {"whose": of, "to": to}
            status, said = await page.ask("PUT", name, "mcp/ours", **body)
            assert status == 200, said

        ann = await join("ann", work)
        await join("ben", work, graph=ann.graph_id)
        body = {"servers": [ours], "whose": "session"}
        assert (await page.ask("POST", "ann", "mcp", **body))[0] == 200
        assert (await page.servers("ann"))["ours"][0] == "session"
        await join("cas", work, graph=ann.graph_id)
        assert [await whose(one) for one in ("ben", "cas")] == ["session"] * 2
        await engine.checkpoint_graph(ann.graph_id)
        files = [*home.glob("*.kohakutr")]
        assert files and not [p for p in files if SECRET.encode() in p.read_bytes()]

        assert await whose("ann") == "session"
        assert (await fork_of("cas"))["ours"][0] == "session"
        # Each in a session of its own from here on.
        await engine.connect(page.creature("ann"), page.creature("ben"), channel="talk")
        await engine.disconnect(
            page.creature("ann"), page.creature("ben"), channel="talk"
        )
        assert page.creature("ann").graph_id != page.creature("ben").graph_id
        assert await whose("ben") == "session"
        for name in ("ben", "cas"):
            path = "mcp/ours?whose=session"
            assert (await page.ask("DELETE", name, path))[0] == 200
        assert (await page.servers("ann"))["ours"][0] == "session"
        await join("dee", work / "deep")
        await join("eva", elsewhere)
        assert [await whose(one) for one in ("dee", "eva")] == [None, None]
        await move("ann", "session", "project")
        everyone = ("ann", "ben", "cas", "dee", "eva")
        told = [await whose(one) for one in everyone]
        assert told == ["project"] * 4 + [None]
        _, choices = await page.ask("GET", "ann", "mcp")
        assert choices["project"]["name"] == "work"
        assert choices["for_whom"] == ["creature", "session", "project", "everyone"]
        dee = page.creature("dee").agent
        for folder, whence in ((elsewhere, None), (work / "deep", "project")):
            dee.workspace.set(str(folder))
            assert await whose("dee") == whence
        at = f"/api/projects/{choices['project']['id']}/mcp"
        for enabled in (False, True):
            await page.put(f"{at}/ours", {"enabled": enabled})
            await whose("dee")
            status = (await page.servers("dee"))["ours"][1]
            assert status == ("connected" if enabled else "off")

        await move("dee", "project", "everyone")
        assert [await whose(one) for one in everyone] == ["everyone"] * 5
        [saved] = load_servers()
        assert saved["env"] == {"ODD_KEY": SECRET}
        await move("eva", "everyone", "creature")
        assert load_servers() == []
        assert [await whose(one) for one in ("ann", "eva")] == [None, "creature"]

        # Two sessions, each with its own server of that name.
        await move("eva", "creature", "session")
        body = {"servers": [{**ours, "env": {}}], "whose": "session"}
        assert (await page.ask("POST", "dee", "mcp", **body))[0] == 200
        dee, eva = page.creature("dee"), page.creature("eva")
        kept = eva.graph_id
        await engine.connect(eva, dee, channel="talk")
        assert dee.graph_id == eva.graph_id == kept
        assert [await whose(one) for one in ("eva", "dee")] == ["session", "creature"]
        env = eva.agent.mcp_servers()["ours"].entry["env"]
        assert env == {"ODD_KEY": SECRET}, "older, and of the session that stays"
        assert (await page.ask("DELETE", "dee", "mcp/ours?whose=session"))[0] == 200
        assert [await whose(one) for one in ("eva", "dee")] == [None, "creature"]


async def test_the_servers_of_a_team_on_two_machines(tmp_path, monkeypatch):
    """added for the session here: the one on the worker has it, with its key → moved to
    the project of that one, a folder of the worker: the one here has lost it, a new one
    in a folder below has it → taken away: nobody has it."""
    work, deep = tmp_path / "there", tmp_path / "there" / "deep"
    deep.mkdir(parents=True)
    ours = {"name": "ours", "command": "no-such", "env": {"ODD_KEY": SECRET}}
    async with host_and_worker(tmp_path, monkeypatch) as one:

        async def start(name: str, folder: Path, node: str) -> str:
            config = AgentConfig(name=name)
            made = await lifecycle.start_creature(
                one.service, config=config, pwd=str(folder), on_node=node
            )
            return made.creatures[0]["creature_id"]

        def of(cid: str) -> ServersOf:
            return ServersOf(one.service, cid, index=one.folders.index)

        def has(cid: str) -> tuple | None:
            engine = one.engine if cid in one.engine else one.node.engine
            found = engine.get_creature(cid).agent.mcp_servers().get("ours")
            return (found.source, found.entry.get("env")) if found else None

        ann = await start("ann", tmp_path, "_host")
        wil = await start("wil", work, "w1")
        await one.service.connect(ann, wil, channel="talk")
        await of(ann).put([ours], "session")
        await wait_until(lambda: has(wil) == ("session", ours["env"]), what="shared")
        await of(wil).move("ours", "session", "project")
        assert has(wil) == ("project", ours["env"])
        await wait_until(lambda: has(ann) is None, what="gone here")
        # Kept there and not here, where only the place is known.
        [far] = [one for one in records_in(projects_path()) if one["node"] == "w1"]
        assert "mcp_servers" not in far and SECRET not in str(
            one.engine.settings_of_host
        )
        mia = await start("mia", deep, "w1")
        await wait_until(lambda: (has(mia) or [""])[0] == "project", what="below")
        assert (await of(mia).project()).path == str(work)
        assert (await of(mia).take("ours", "project"))["servers"] == []
        await one.engine.get_creature(wil).agent.look_for_mcp_servers()
        assert has(wil) is None
