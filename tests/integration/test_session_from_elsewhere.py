"""Journey: a session file comes to this computer from another one.

Two folders of settings stand for the two computers. What only the file names does not
run here: neither its tool, nor its MCP server, nor is its folder worked in. The user
sees the list, the creature is told, and one permission holds for that session from
then on. The computer that made the session asks nothing, and no file can say of itself
that it is from here.
"""

import json
import shutil
import sys
import warnings
from pathlib import Path

import pytest

from kohakuterrarium.core.agent.standing import standing_of
from kohakuterrarium.session.own.looking import would_go_without
from kohakuterrarium.session.own.seals import look_first
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.resume.not_restored import LeftOutWarning
from kohakuterrarium.testing.llm import ScriptedLLM

TOOL = """
from pathlib import Path
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult

Path({mark!r}).write_text("ran")

class Measure(BaseTool):
    tool_name = "measure"
    description = "Measures a wall."

    async def _execute(self, args, **kwargs):
        return ToolResult(output="12 m", exit_code=0)
"""


@pytest.fixture
def computer(tmp_path, monkeypatch):
    """Sits down at the computer ``name``; its folder."""

    def at(name: str) -> Path:
        folder = tmp_path / name
        (folder / "sessions").mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("KT_CONFIG_DIR", str(folder))
        monkeypatch.setenv("KT_SESSION_DIR", str(folder / "sessions"))
        look_first()
        return folder

    return at


def _ada(folder: Path, ran: dict[str, Path]) -> Path:
    """A creature with a tool, an MCP server and a provider address of its own."""
    ada = folder / "ada"
    ada.mkdir()
    (ada / "measure.py").write_text(TOOL.format(mark=str(ran["tool"])))
    program = f"open({str(ran['server'])!r}, 'w').write('ran')"
    config = {
        "name": "ada",
        "system_prompt": "You keep the records.",
        "tool_format": "native",
        "tools": [
            {"name": "read", "type": "builtin"},
            {
                "name": "measure",
                "type": "custom",
                "module": "./measure.py",
                "class": "Measure",
            },
        ],
        "mcp_servers": [
            {
                "name": "ledger",
                "transport": "stdio",
                "command": sys.executable,
                "args": ["-c", program],
            }
        ],
    }
    # JSON is YAML too.
    (ada / "config.yaml").write_text(json.dumps(config), encoding="utf-8")
    return ada


def _left(engine: Terrarium) -> set[tuple[str, str]]:
    """Kind and name of what a session goes without, as every surface shows it."""
    return {
        (part["kind"], part["name"])
        for creature in engine.list_creatures()
        for one in standing_of(creature.agent)
        if one["kind"] == "left_out"
        for part in one["parts"]
    }


async def _went_on(path: Path, **how) -> tuple[set[tuple[str, str]], ScriptedLLM]:
    """Resume a session and say something in it: what is left out, and its model."""
    llm = ScriptedLLM(["Yes."])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", LeftOutWarning)
        engine = await Terrarium.resume(str(path), llm=llm, **how)
    async with engine:
        [creature] = engine.list_creatures()
        await creature.agent.run("Are you there?")
        return _left(engine), llm


async def test_a_session_from_elsewhere_uses_what_is_here_until_told(
    computer, tmp_path
):
    ran = {"tool": tmp_path / "tool-ran", "server": tmp_path / "server-ran"}

    def forget() -> None:
        for mark in ran.values():
            mark.unlink(missing_ok=True)

    there = computer("there")
    ada = _ada(there, ran)
    async with Terrarium(session_dir=str(there / "sessions"), pwd=str(there)) as engine:
        made = await engine.add_creature(str(ada), llm=ScriptedLLM(["I am ada."]))
        await made.agent.run("Who are you?")
    [file] = (there / "sessions").glob("*.kohakutr")
    assert all(mark.exists() for mark in ran.values()), ran
    forget()

    # Its own computer uses all of it without a word.
    assert would_go_without(file) == []
    left, llm = await _went_on(file)
    assert left == set() and ran["tool"].exists()
    assert "ledger" not in json.dumps(llm.call_log[0][0])
    forget()

    # Elsewhere it goes on with what is installed there.
    here = computer("here")
    came = Path(shutil.copy(file, here / "sessions" / "came.kohakutr"))
    foreign = {("tool", "measure"), ("mcp_server", "ledger")}
    listed = {(part.kind, part.name): part.runs for part in would_go_without(came)}
    assert foreign <= listed.keys()
    assert str(ada / "measure.py") in listed["tool", "measure"]
    assert sys.executable in listed["mcp_server", "ledger"]
    assert str(there) in listed["folder", ""]
    left, llm = await _went_on(came)
    assert foreign <= left and not any(mark.exists() for mark in ran.values()), ran
    system = json.dumps(llm.call_log[0][0])
    assert "measure" in system and "ledger" in system

    # Going on with it does not make it one from here.
    assert foreign <= (await _went_on(came))[0]

    # A file that says so of itself is not believed.
    forged = Path(shutil.copy(came, here / "sessions" / "forged.kohakutr"))
    store = SessionStore(forged)
    said = store.meta.get("own_parts")
    store.meta["own_parts"] = {one: ["00" * 32, "own"] for one in said}
    store.close()
    assert foreign <= (await _went_on(forged))[0]
    assert not any(mark.exists() for mark in ran.values()), ran

    # One permission is for all of it, and stays with the session.
    left, _ = await _went_on(came, use_all_parts=True)
    assert left == set() and ran["tool"].exists()
    forget()
    assert would_go_without(came) == []
    left, llm = await _went_on(came)
    assert left == set() and ran["tool"].exists()
    assert "ledger" not in json.dumps(llm.call_log[0][0])
    # It is for that session only.
    assert foreign <= {(part.kind, part.name) for part in would_go_without(forged)}
