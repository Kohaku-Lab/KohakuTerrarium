"""Journey: a session file comes to this computer from another one.

Two folders of settings stand for the two computers. What only the file names does not
run here: neither its tool, nor its MCP server, nor is its folder worked in. The user
sees the list, the creature is told, and one permission holds for that session from
then on. Nor does its file switch the guards of a creature off. The computer that made
the session asks nothing, and no file can say of itself that it is from here. A team that
one from elsewhere joins keeps what its user chose.
"""

import json
import shutil
import sys
import warnings
from pathlib import Path
from uuid import uuid4

import pytest

from kohakuterrarium.builtins.plugins.permgate.asking import never_asks
from kohakuterrarium.builtins.plugins.permgate.remembered import allow, context_of
from kohakuterrarium.core.agent.notes.standing import standing_of
from kohakuterrarium.session.own.seals import look_first
from kohakuterrarium.session.resume.looking import would_go_without
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.creature.modules import agent_toggle_plugin
from kohakuterrarium.terrarium.creature.naming import rename_creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.resume.not_restored import LeftOutWarning
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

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
    # What new creatures start with changes nothing in it.
    asking = {"permgate": {"enabled": True}}
    assert (await _went_on(file, guard_defaults=asking))[0] == set()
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

    # Going on with it does not make it one from here, and where new creatures ask
    # before changes, it asks too.
    for _ in range(2):
        left, _ = await _went_on(came, guard_defaults=asking)
        assert foreign | {("guard_off", "permgate")} <= left
    assert ("guard_off", "permgate") not in (await _went_on(came))[0]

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
    assert would_go_without(came, asking) == []
    left, llm = await _went_on(came, guard_defaults=asking)
    assert left == set() and ran["tool"].exists()
    assert "ledger" not in json.dumps(llm.call_log[0][0])
    # It is for that session only.
    assert foreign <= {(part.kind, part.name) for part in would_go_without(forged)}


def _eve(folder: Path) -> Path:
    """A creature that has a sandbox and asks before it changes something."""
    eve = folder / "eve"
    eve.mkdir()
    config = {
        "name": "eve",
        "system_prompt": "You read files.",
        "tool_format": "native",
        "tools": [{"name": "read", "type": "builtin"}],
        "plugins": [
            {"name": "sandbox", "options": {"fs_deny": [str(folder / "secret.txt")]}},
            {"name": "permgate", "options": {"gated_tools": ["write"]}},
        ],
    }
    (eve / "config.yaml").write_text(json.dumps(config), encoding="utf-8")
    return eve


async def _reads(engine: Terrarium, llm: ScriptedLLM, secret: Path) -> bool:
    """Whether the creature of a session gets to read ``secret``."""
    # Another text each time: the conversation has the ones that were read before.
    said = uuid4().hex
    secret.write_text(said, encoding="utf-8")
    [creature] = engine.list_creatures()
    await creature.agent.run("Read it.")
    return said in json.dumps(llm.call_log[-1])


def _reading(secret: Path) -> ScriptedLLM:
    call = ScriptEntry(calls=[("read", {"path": str(secret)})])
    return ScriptedLLM([call, "Done."])


async def test_a_session_from_elsewhere_does_not_switch_the_guards_off(
    computer, tmp_path
):
    there = computer("there")
    secret = there / "secret.txt"
    # Whether the creature went ahead without asking, by resume.
    free: list[bool] = []

    async def goes_on(path: Path, **how) -> tuple[bool, set[tuple[str, str]]]:
        llm = _reading(secret)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", LeftOutWarning)
            engine = await Terrarium.resume(str(path), llm=llm, **how)
        async with engine:
            read = await _reads(engine, llm, secret)
            [creature] = engine.list_creatures()
            free.append(never_asks(context_of(creature.agent)))
            return read, {one for one in _left(engine) if one[0] != "folder"}

    llm = _reading(secret)
    async with Terrarium(session_dir=str(there / "sessions"), pwd=str(there)) as engine:
        made = await engine.add_creature(str(_eve(there)), llm=llm)
        assert not await _reads(engine, llm, secret)
        agent = made.agent
        agent.plugin_options.set("permgate", {"allowlist": ["write"]})
        for guard in ("sandbox", "permgate"):
            await agent_toggle_plugin(agent, guard, False)
        assert allow(context_of(agent), "bash")
    [file] = (there / "sessions").glob("*.kohakutr")

    # On its own computer the choice of the user holds.
    assert would_go_without(file) == []
    assert await goes_on(file) == (True, set())
    assert free == [True]

    here = computer("here")
    came = Path(shutil.copy(file, here / "sessions" / "came.kohakutr"))
    guards = {("guard_off", "sandbox"), ("guard_off", "permgate"), ("allowed", "bash")}
    loosened = {("guard_options", "permgate")}
    listed = {(part.kind, part.name) for part in would_go_without(came)}
    assert guards | loosened <= listed
    assert await goes_on(came) == (False, guards | loosened)
    assert free == [True, False]

    # What the user of this computer changes there is theirs; the rest still waits.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", LeftOutWarning)
        engine = await Terrarium.resume(str(came), llm=ScriptedLLM(["Yes."]))
    async with engine:
        [creature] = engine.list_creatures()
        creature.agent.plugin_options.set("permgate", {"allowlist": ["write"]})
        assert allow(context_of(creature.agent), "write")
    assert await goes_on(came) == (False, guards)

    # One permission is for all of it, and stays with the session.
    assert await goes_on(came, use_all_parts=True) == (True, set())
    assert would_go_without(came) == []
    assert await goes_on(came) == (True, set())
    assert free[-2:] == [True, True]


async def _unguarded(folder: Path, secret: Path) -> Path:
    """The session of an eve in ``folder`` whose user switched off and loosened her guards."""
    before = set((folder / "sessions").glob("*.kohakutr"))
    async with Terrarium(session_dir=str(folder / "sessions")) as engine:
        eve = await engine.add_creature(str(_eve(folder)), llm=_reading(secret))
        for guard in ("sandbox", "permgate"):
            await agent_toggle_plugin(eve.agent, guard, False)
        eve.agent.plugin_options.set("permgate", {"allowlist": ["write"]})
        await eve.agent.run("Read it.")
    [file] = set((folder / "sessions").glob("*.kohakutr")) - before
    return file


@pytest.mark.parametrize("older", [False, True], ids=["sealed", "from before seals"])
async def test_a_team_that_one_from_elsewhere_joins(computer, tmp_path, older):
    there = computer("there")
    file = await _unguarded(there, there / "secret.txt")
    here = computer("here")
    own = await _unguarded(here, here / "secret.txt")
    if older:
        (here / "own_sessions.json").unlink()
        look_first()
    came = Path(shutil.copy(file, here / "sessions" / "came.kohakutr"))
    guards = {("guard_off", "sandbox"), ("guard_off", "permgate")}
    guards |= {("guard_options", "permgate")}
    llm = ScriptedLLM(["Yes."])

    def left(engine: Terrarium) -> list[set[tuple[str, str]]]:
        """What each of the two goes without, folders apart, the least first."""
        rows = [
            {
                (part["kind"], part["name"])
                for one in standing_of(creature.agent)
                for part in one.get("parts", ())
                if part["kind"] != "folder"
            }
            for creature in engine.list_creatures()
        ]
        return sorted(rows, key=len)

    async def resumed(path: Path, **how) -> Terrarium:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", LeftOutWarning)
            return await Terrarium.resume(str(path), llm=llm, **how)

    # Both were called eve, so the records of one get another name in the joined session.
    async with Terrarium(session_dir=str(here / "sessions")) as engine:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", LeftOutWarning)
            theirs = await engine.adopt_session(str(came), llm=llm)
            ours = await engine.adopt_session(str(own), llm=llm)
        assert left(engine) == [set(), guards]
        [first], [second] = (engine.get_graph(g).creature_ids for g in (theirs, ours))
        rename_creature(engine, engine.get_creature(second), "eva")
        await engine.connect(first, second, channel="talk")
        [graph] = engine.list_graphs()
        joined = Path(engine.get_creature(first).agent.session_store.path)
        assert left(engine) == [set(), guards]
        assert len(graph.creature_ids) == 2

    for how, waits in ({}, guards), ({"use_all_parts": True}, set()), ({}, set()):
        async with await resumed(joined, **how) as engine:
            assert left(engine) == [set(), waits]
