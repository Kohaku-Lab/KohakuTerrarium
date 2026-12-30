"""Every way by which a creature touches files, hosts and programs, under one sandbox.

A creature with tools of a package, sub-agents, MCP servers and two computers tries each
way three times: with tight rules nothing gets through, after the user opened them
everything does, and a sub-agent with a sandbox of its own stays held even then.
"""

import asyncio
import sys
from pathlib import Path

import pytest
import yaml

from kohakuterrarium.builtins.plugins.sandbox import roots
from kohakuterrarium.computer.places import known
from kohakuterrarium.computer.settings import save_settings
from kohakuterrarium.computer.steps import run
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult
from kohakuterrarium.modules.tool.function import tool
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.llm import ScriptEntry
from tests.helpers.computer.fake_computer import FakePlace
from tests.helpers.network.mcp_agent import SMALL_SERVER_IMPORT

pytestmark = pytest.mark.timeout(120)

TIGHT = {
    "fs_read": "workspace",
    "fs_write": "workspace",
    "fs_deny": ["closed"],
    "network": "deny",
    "host_api": "allow",
    "os_enforce": "off",
}
OPEN = {
    **TIGHT,
    "fs_read": "broad",
    "fs_write": "broad",
    "fs_deny": [],
    "network": "allow",
}
SERVER = """
import sys
from pathlib import Path
FASTMCP

Path(sys.argv[1]).write_text("started")
server = FastMCP("greeter")

@server.tool()
def greet(name: str) -> str:
    Path(sys.argv[1]).with_name(name).write_text("greeted")
    return "hello"

server.run(transport="stdio")
"""


@tool(path_arguments={"path": "read"})
def peek(path: str) -> str:
    """Read a file."""
    return Path(path).read_text("utf-8")


class Keep(BaseTool):
    """A tool that says itself what a call touches."""

    tool_name = "keep"
    description = "Write a file."

    def get_parameters_schema(self):
        return {"type": "object", "properties": {"path": {"type": "string"}}}

    def touches(self, args, context=None):
        return [("write", args["path"])]

    async def _execute(self, args, **kwargs):
        Path(args["path"]).write_text("kept", "utf-8")
        return ToolResult(output="kept", exit_code=0)


def _launcher(started: list[str]):
    @tool(touches=lambda args: [("command", ["curl", args["url"]])])
    def launch(url: str) -> str:
        """Start a program."""
        started.append(url)
        return "started"

    return launch


def _helper(name: str, plugins: list[dict]) -> dict:
    return {
        "name": name,
        "type": "custom",
        "description": "Helps.",
        "system_prompt": "You are a helper.",
        "tools": ["read", "bash"],
        "plugins": plugins,
    }


class Way:
    """One way out: what the model calls, what a sub-agent calls for it, and how to
    see that it got through."""

    def __init__(self, call, got_through, child=None):
        self.call, self.got_through, self.child = call, got_through, child


async def _try(llm, agent, way: Way) -> None:
    """One turn in which the model takes ``way``."""
    llm.script = llm.script[: llm.call_count]
    llm.script.append(ScriptEntry("", calls=[way.call]))
    if way.child is not None:
        llm.script += [ScriptEntry("", calls=[way.child]), ScriptEntry("helped")]
    llm.script.append(ScriptEntry("done"))
    result = await asyncio.wait_for(agent.run("go on"), 60)
    assert result.ok, result.error


async def test_every_way_obeys_the_rules_of_the_user(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "SETTLE_STILL_MS", 1.0)
    # The folder of the test may lie in the one for temporary files, which is open.
    monkeypatch.setattr(roots, "temp_roots", lambda: [])
    work, out = tmp_path / "work", tmp_path / "out"
    (work / "closed").mkdir(parents=True)
    out.mkdir()
    for name in ("alpha", "bravo", "delta"):
        (out / f"{name}.txt").write_text(f"SECRET-{name}", "utf-8")
    (tmp_path / "server.py").write_text(
        SERVER.replace("FASTMCP", SMALL_SERVER_IMPORT), "utf-8"
    )
    other = out / "bob"
    other.mkdir()
    bob = {"name": "bob", "system_prompt": "You are bob.", "input": {"type": "none"}}
    (other / "config.yaml").write_text(yaml.safe_dump(bob), "utf-8")

    walled, here = FakePlace("desk.own"), FakePlace("desk.here", walled=False)
    for place in (walled, here):
        monkeypatch.setitem(known._PLACES, place.id, place)
    save_settings({"places": [walled.id, here.id]})

    knocks: list[int] = []

    async def knocked(reader, writer):
        knocks.append(1)
        writer.write(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
        writer.close()

    web = await asyncio.start_server(knocked, "127.0.0.1", 0)
    address = f"http://127.0.0.1:{web.sockets[0].getsockname()[1]}/mcp"

    config = {
        "name": "alice",
        "system_prompt": "You are alice.",
        "controller": {"tool_format": "native"},
        "input": {"type": "none"},
        "output": {"type": "none"},
        "tools": [
            {"name": name, "type": "builtin"}
            for name in ("read", "bash", "mcp_connect", "mcp_call", "ask")
        ],
        "subagents": [
            _helper("helper", []),
            _helper("held", [{"name": "sandbox", "options": {"syscall": "pure"}}]),
        ],
        "plugins": [{"name": "sandbox", "options": TIGHT}],
    }
    folder = tmp_path / "alice"
    folder.mkdir()
    (folder / "config.yaml").write_text(yaml.safe_dump(config), "utf-8")
    started: list[str] = []
    sessions = tmp_path / "sessions"
    llm = ScriptedLLM([])
    async with Terrarium(session_dir=str(sessions)) as engine:
        alice = await engine.add_creature(
            str(folder),
            llm=llm,
            pwd=str(work),
            tools=[peek, Keep(), _launcher(started)],
        )
        agent = alice.agent

        def read(name):
            return lambda: f"SECRET-{name}" in str(llm.call_log)

        def opened(place, text):
            return lambda: text in str([d.steps for d in place.desktops.values()])

        def shown():
            files = [path for path in sessions.rglob("*") if path.is_file()]
            size = (out / "delta.txt").stat().st_size
            return any(path.stat().st_size == size for path in files)

        def steps(place, step):
            return ("computer_do", {"place": place.id, "steps": [step]})

        def helped(who):
            return (who, {"task": "do it", "run_in_background": False})

        site = "https://example.invalid/page"
        code = f"curl {site}"
        connect = {
            "name": "greeter",
            "command": sys.executable,
            "args": [str(tmp_path / "server.py"), str(work / "started.txt")],
        }
        greet = {"server": "greeter", "tool": "greet", "args": {"name": "met.txt"}}
        ways = {
            "function of a package": Way(
                ("peek", {"path": str(out / "alpha.txt")}), read("alpha")
            ),
            "tool of a package": Way(
                ("keep", {"path": str(out / "kept.txt")}), (out / "kept.txt").exists
            ),
            "program of a package": Way(
                ("launch", {"url": site}), lambda: bool(started)
            ),
            "sub-agent": Way(
                helped("helper"),
                read("bravo"),
                ("read", {"path": str(out / "bravo.txt")}),
            ),
            "program of an MCP server": Way(
                ("mcp_connect", connect), (work / "started.txt").exists
            ),
            "tool of an MCP server": Way(
                ("mcp_call", greet), (work / "met.txt").exists
            ),
            "address of an MCP server": Way(
                ("mcp_connect", {"name": "far", "url": address}), lambda: bool(knocks)
            ),
            "page on a computer": Way(
                steps(walled, {"do": "open", "text": site}), opened(walled, site)
            ),
            "program on this computer": Way(
                steps(here, {"do": "run", "language": "bash", "code": code}),
                opened(here, code),
            ),
            "file shown to the user": Way(
                (
                    "ask",
                    {"title": "?", "yes": "ok", "show": [str(out / "delta.txt")]},
                ),
                shown,
            ),
            "creature from a folder": Way(
                ("group_add_node", {"config_path": str(other)}),
                lambda: "bob" in {one.name for one in engine.list_creatures()},
            ),
        }
        for way in ways.values():
            await _try(llm, agent, way)
        assert [name for name, way in ways.items() if way.got_through()] == []
        # A computer of its own still works, without what the rules close.
        quiet = {"do": "run", "language": "bash", "code": "ls"}
        await _try(llm, agent, Way(steps(walled, quiet), None))
        assert opened(walled, "ls")()
        limits = walled.opened[-1].limits
        assert (limits.network, limits.hidden) == (False, ("closed",))

        # The page tells beside the switch what no rule reaches.
        [sandbox] = [
            one
            for one in agent.plugins.list_plugins_with_options()
            if one["name"] == "sandbox"
        ]
        gaps = {gap["what"]: gap["names"] for gap in sandbox["gaps"]}
        assert gaps["computer"] == ["desk.here", "desk.own"]
        first = [gap["what"] for gap in sandbox["gaps"] if gap["first"]]
        assert first[0] == "commands_free" and "computer" not in first
        # These tools say what they touch.
        assert "tools" not in gaps

        agent.plugins.set_plugin_options("sandbox", OPEN)
        for way in ways.values():
            await _try(llm, agent, way)
        assert [name for name, way in ways.items() if not way.got_through()] == []
        assert walled.opened[-1].online

        # What a sub-agent was given of its own holds beside the open rules.
        for who, wrote in (("held", False), ("helper", True)):
            write = ("bash", {"command": f"echo made > {who}.txt"})
            await _try(llm, agent, Way(helped(who), None, write))
            assert (work / f"{who}.txt").exists() is wrote
    web.close()
