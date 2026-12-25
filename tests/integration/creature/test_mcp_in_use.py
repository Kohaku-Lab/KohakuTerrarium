"""An MCP server as people use one: pasted from its README while a creature runs."""

import json
import re
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.identity import mcp as routes
from kohakuterrarium.core.config.load import build_agent_config
from kohakuterrarium.terrarium.engine.engine import Terrarium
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


def _last_results(llm: ScriptedLLM) -> list[dict]:
    """What the model was told at the last request after its own last words."""
    asked = llm.call_log[-1]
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
