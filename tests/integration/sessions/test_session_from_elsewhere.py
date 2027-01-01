"""Journey: a session file comes to this computer from another one.

Two folders of settings stand for the two computers. What only the file names does not
run here: neither its tool, nor its MCP server, nor is its folder worked in. The user
sees the list, the creature is told, and one permission holds for that session from
then on. Nor does its file switch the guards of a creature off. The computer that made
the session asks nothing, and no file can say of itself that it is from here. A team that
one from elsewhere joins keeps what its user chose. A recipe on a third computer is not
read there before the user allows it, and a session that lay in the folder before KT was
ever used is not from here.
"""

import ctypes
import json
import os
import shutil
import sqlite3
import sys
import warnings
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import pytest

from kohakuterrarium.builtins.plugins.permgate.asking import never_asks
from kohakuterrarium.builtins.plugins.permgate.remembered import allow, context_of
from kohakuterrarium.core.agent.notes.standing import standing_of
from kohakuterrarium.core.config.foreign.parts import WITH_LATE
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.session.own.parts import saved_parts
from kohakuterrarium.session.own.seals import look_first
from kohakuterrarium.session.resume.looking import would_go_without
from kohakuterrarium.session.search.beside import history_beside
from kohakuterrarium.session.search.models.embedding import session_embedding
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.studio.persistence.files.bring_in import import_session_file
from kohakuterrarium.studio.persistence.fork import fork_session_handler
from kohakuterrarium.studio.persistence.giving.copies import Receiver, give_session
from kohakuterrarium.terrarium.config import load_terrarium_config
from kohakuterrarium.terrarium.creature.modules import agent_toggle_plugin
from kohakuterrarium.terrarium.creature.naming import rename_creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.recipe.again import said_by_recipe
from kohakuterrarium.terrarium.resume.not_restored import LeftOutWarning
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.sessions.session_formats import store_whole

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
    # What the model is asked with, and what a search would load into KT.
    config["extra_body"] = {"store": True}
    config["history"] = {"embedding": {"provider": "model2vec", "model": "far/away"}}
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
    assert "measure" not in json.dumps(llm.call_log[0][0])
    # What new creatures start with changes nothing in it.
    asking = {"permgate": {"enabled": True}}
    assert (await _went_on(file, guard_defaults=asking))[0] == set()
    forget()

    # Nor does it ask after an update, when it was sealed by a KT that did not know of
    # every part. That says nothing elsewhere.
    earlier = Path(shutil.copy(file, there / "sessions" / "earlier.kohakutr"))
    _as_sealed_before(earlier)
    assert would_go_without(earlier) == []

    # Elsewhere it goes on with what is installed there.
    here = computer("here")
    came = Path(shutil.copy(file, here / "sessions" / "came.kohakutr"))
    foreign = {("tool", "measure"), ("mcp_server", "ledger")}
    foreign |= {("model_options", ""), ("search", "far/away")}
    listed = {(part.kind, part.name): part.runs for part in would_go_without(came)}
    assert foreign <= listed.keys()
    assert str(ada / "measure.py") in listed["tool", "measure"]
    assert sys.executable in listed["mcp_server", "ledger"]
    assert str(there) in listed["folder", ""]
    older = Path(shutil.copy(earlier, here / "sessions" / "older.kohakutr"))
    assert foreign <= {(part.kind, part.name) for part in would_go_without(older)}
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
    assert "measure" not in json.dumps(llm.call_log[0][0])
    # It is for that session only.
    assert foreign <= {(part.kind, part.name) for part in would_go_without(forged)}


def _used_before(home: Path) -> None:
    """Leave in ``home`` what an earlier KT does."""
    log = home / "logs" / "a.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.touch()
    os.utime(log, (0, 0))


def _as_sealed_before(path: Path) -> None:
    """Take from a session the seals that an earlier KT did not make."""
    store = SessionStore(path)
    late = {part.fingerprint for part in saved_parts(store.load_meta()) if part.late}
    late.add(WITH_LATE.fingerprint)
    seals = store.meta["own_parts"]
    assert late <= seals.keys() and len(late) == 3
    store.meta["own_parts"] = {k: v for k, v in seals.items() if k not in late}
    store.close()


async def test_what_was_there_before_the_first_start(tmp_path, monkeypatch, computer):
    ran = {"tool": tmp_path / "tool-ran", "server": tmp_path / "server-ran"}
    there = computer("there")
    async with Terrarium(session_dir=str(there / "sessions")) as engine:
        await engine.add_creature(str(_ada(there, ran)), llm=ScriptedLLM(["Yes."]))
    [file] = (there / "sessions").glob("*.kohakutr")

    def asks(name: str) -> bool:
        home = tmp_path / name
        (home / "sessions").mkdir(parents=True, exist_ok=True)
        came = shutil.copy(file, home / "sessions" / "came.kohakutr")
        return bool(would_go_without(computer(name) / "sessions" / Path(came).name))

    # Into the home of a KT that nobody used yet.
    assert asks("new")
    (tmp_path / "installed" / "runtime").mkdir(parents=True)
    (tmp_path / "installed" / "app-settings.json").write_text("{}")
    os.utime(tmp_path / "installed" / "app-settings.json", (0, 0))
    assert asks("installed")
    # What an earlier KT saved, before sessions had seals, is one's own.
    _used_before(tmp_path / "used")
    assert not asks("used")


# As 2.2.7 writes it when it makes a session file.
MINTED = (
    "[15:16:12] [...um.session.autosession] [INFO] Session store minted "
    "[graph_id=graph_1, path={}, fresh=True]\n"
)


@pytest.mark.parametrize(
    "case, is_own",
    [
        ("made after going back", True),
        ("made in another folder", True),
        ("went on after going back", True),
        ("no log", False),
        ("a log of another place", False),
        ("quoted in a log", False),
        ("made by a KT that seals", False),
        ("brought in later", False),
    ],
)
async def test_what_an_earlier_kt_made_after_the_first_start(
    tmp_path, monkeypatch, computer, case, is_own
):
    ran = {"tool": tmp_path / "tool-ran", "server": tmp_path / "server-ran"}
    there = computer("there")
    async with Terrarium(session_dir=str(there / "sessions")) as engine:
        made = await engine.add_creature(
            str(_ada(there, ran)), llm=ScriptedLLM(["Yes."])
        )
        await made.agent.run("Hello?")
    [file] = (there / "sessions").glob("*.kohakutr")
    store = SessionStore(file)
    del store.meta["own_parts"]
    store.close()
    if case != "made by a KT that seals":
        store_whole(file, version=2)

    _used_before(tmp_path / "here")
    here = tmp_path / "here"
    folder = here / "sessions"
    if case == "went on after going back":
        folder.mkdir()
        shutil.copy(file, folder / "back.kohakutr")
    computer("here")
    if case == "made in another folder":
        folder = tmp_path / "shelf"
        folder.mkdir()
    back = folder / "back.kohakutr"
    line = MINTED.format(back)
    match case:
        case "went on after going back":
            with closing(sqlite3.connect(back)) as db, db:
                db.execute("CREATE TABLE more AS SELECT randomblob(9000)")
            line = ""
        case "no log":
            line = ""
        case "a log of another place":
            line = MINTED.format(tmp_path / "gone" / back.name)
        case "quoted in a log":
            line = f"[15:16:12] [...agent.turn.run] [INFO] Said [text={line.strip()}]\n"
    (here / "logs" / "2026-12-29_151609_pid4711_fea6dc3b.log").write_text(
        f"[15:16:09] [kohakuterrarium.startup] [INFO] begins\n{line}", encoding="utf-8"
    )
    if case == "brought in later":
        sent = Path(shutil.copy(file, tmp_path / back.name))
        assert import_session_file(sent, folder) == back.stem
    elif not back.exists():
        shutil.copy(file, back)

    assert (not would_go_without(back)) == is_own
    left, _ = await _went_on(back)
    assert (not left) == is_own
    if is_own:
        # Also once KT has removed its old log files.
        shutil.rmtree(here / "logs")
        assert (await _went_on(back))[0] == set()


async def test_the_index_beside_a_session_names_no_model_for_others(computer, tmp_path):
    there = computer("there")
    async with Terrarium(session_dir=str(there / "sessions")) as engine:
        ada = AgentConfig(name="ada")
        made = await engine.add_creature(ada, llm=ScriptedLLM(["Pears."]))
        await made.agent.run("What grows here?")
    [file] = (there / "sessions").glob("*.kohakutr")
    named = {"provider": "model2vec", "model": "far/away"}
    with (
        closing(SessionStore.open_readonly(file)) as store,
        closing(history_beside(file, store)) as index,
    ):
        index.remember_model(named)

    def searched_with(path: Path) -> dict:
        with closing(SessionStore.open_readonly(path)) as store:
            return session_embedding(store)

    assert searched_with(file) == named
    here = computer("here")
    shutil.copytree(there / "sessions", here / "sessions", dirs_exist_ok=True)
    assert searched_with(here / "sessions" / file.name) == {"provider": "auto"}


def _as_on_a_share(folder: Path) -> Path:
    """``folder`` of this disk, by a name that is told from its drive like a share."""
    name = ctypes.create_unicode_buffer(60)
    root = os.path.splitdrive(folder)[0] + os.sep
    assert ctypes.windll.kernel32.GetVolumeNameForVolumeMountPointW(root, name, 60)
    return Path(name.value) / folder.relative_to(root)


@pytest.mark.skipif(os.name != "nt", reason="only Windows signs in at a named computer")
@pytest.mark.parametrize("answers", [True, False], ids=["there", "gone"])
async def test_a_recipe_on_a_third_computer(computer, tmp_path, answers):
    """A session of an older format has its recipe only by name."""
    there, folder = computer("there"), tmp_path / "recipes"
    ran = {"tool": tmp_path / "tool-ran", "server": tmp_path / "server-ran"}
    folder.mkdir()
    _ada(folder, ran)
    recipe = {
        "name": "yard",
        "creatures": [
            {
                "name": "ada",
                "base_config": "./ada",
                "channels": {"listen": ["news"], "can_send": []},
            },
            {
                "name": "bo",
                "system_prompt": "You are bo.",
                "channels": {"listen": [], "can_send": ["news"]},
            },
        ],
        "channels": {"news": {"description": "What is new."}},
    }
    said = json.dumps({"terrarium": recipe})
    (folder / "terrarium.yaml").write_text(said, encoding="utf-8")
    async with Terrarium(session_dir=str(there / "sessions"), pwd=str(there)) as engine:
        llm = ScriptedLLM(["I am ada.", "I am bo."])
        await engine.apply_recipe(str(folder / "terrarium.yaml"), llm=llm)
        for creature in engine.list_creatures():
            await creature.agent.run("Who are you?")
    [file] = (there / "sessions").glob("*.kohakutr")

    here = computer("here")
    came = Path(shutil.copy(file, here / "sessions" / "came.kohakutr"))
    named = _as_on_a_share(folder) / "terrarium.yaml"
    store = SessionStore(came)
    for key in (MANIFEST_KEY, "runtime_topology", "own_parts"):
        store.meta.delete(key)
    described = load_terrarium_config(folder)
    for key, value in said_by_recipe(described, str(named)).items():
        store.meta[key] = value
    store.close()
    for mark in ran.values():
        mark.unlink(missing_ok=True)

    async def opened(**how) -> tuple[Terrarium, dict]:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", LeftOutWarning)
            llm = ScriptedLLM(["Yes."])
            engine = await Terrarium.resume(str(came), llm=llm, **how)
        return engine, {one.name: one for one in engine.list_creatures()}

    def team(engine: Terrarium) -> tuple[set[str], set[str], set[str]]:
        [graph] = engine.list_graphs()
        named = {one.creature_id: one.name for one in engine.list_creatures()}
        heard = {named[c] for c, on in graph.listen_edges.items() if "news" in on}
        sent = {named[c] for c, on in graph.send_edges.items() if "news" in on}
        return set(named.values()), heard, sent

    # It opens without a word to the other computer, the team and the talk are there.
    file_part = ("file", "recipe")
    assert file_part in {(one.kind, one.name) for one in would_go_without(came)}
    for _ in range(2):
        engine, by_name = await opened()
        async with engine:
            assert team(engine) == ({"ada", "bo"}, {"ada"}, {"bo"})
            assert file_part in _left(engine)
            talk = str(by_name["bo"].agent.controller.conversation.to_messages())
            assert "I am bo." in talk and "You are bo." in talk
            assert "measure" not in by_name["ada"].agent.registry.list_tools()
    assert file_part in {(one.kind, one.name) for one in would_go_without(came)}

    if not answers:
        (folder / "terrarium.yaml").unlink()
        with pytest.raises(SessionNotResumableError):
            await opened(use_all_parts=True)
        engine, _ = await opened()
        async with engine:
            assert team(engine)[0] == {"ada", "bo"} and file_part in _left(engine)
        return
    # One permission, and the team is what its recipe says.
    for how in {"use_all_parts": True}, {}:
        engine, by_name = await opened(**how)
        async with engine:
            assert team(engine) == ({"ada", "bo"}, {"ada"}, {"bo"})
            assert _left(engine) == set()
            assert "measure" in by_name["ada"].agent.registry.list_tools()
            talk = str(by_name["ada"].agent.controller.conversation.to_messages())
            assert "I am ada." in talk and "You keep the records." in talk
    assert would_go_without(came) == [] and ran["tool"].exists()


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


# Puts back whatever is changed in the rows that are there, or deleted.
_PUTS_BACK = """
CREATE TABLE was AS SELECT key AS k, value AS v FROM state;
CREATE TRIGGER back AFTER UPDATE ON state
WHEN new.value IS NOT (SELECT v FROM was WHERE k = new.key)
BEGIN UPDATE state SET value = (SELECT v FROM was WHERE k = new.key)
WHERE key = new.key AND EXISTS (SELECT 1 FROM was WHERE k = new.key); END;
CREATE TRIGGER again AFTER DELETE ON state
BEGIN INSERT INTO state SELECT k, v FROM was WHERE k = old.key; END;
"""


async def _opened(file: Path, here: Path) -> Path:
    return Path(shutil.copy(file, here / "sessions" / file.name))


async def _imported(file: Path, here: Path) -> Path:
    name = import_session_file(file, here / "sessions")
    [came] = (here / "sessions").glob(f"{name}.*")
    return came


async def _forked(file: Path, here: Path) -> Path:
    came = await _opened(file, here)
    with closing(SessionStore.open_readonly(came)) as store:
        last = store.global_max_event_id
    return Path((await fork_session_handler(came, at_event_id=last))["path"])


async def _given(file: Path, here: Path) -> Path:
    (here / "work").mkdir()
    to = Receiver(here / "others", here / "work")
    given = give_session(await _opened(file, here), to, "Ada")
    [came] = (here / "others").glob(f"{given.session}.*")
    return came


@pytest.mark.parametrize("version", [2, 3, 4])
@pytest.mark.parametrize("comes", [_opened, _imported, _forked, _given])
async def test_what_is_held_back_stays_so_whatever_the_file_has(
    computer, comes, version
):
    there = computer("there")
    secret = there / "secret.txt"
    file = await _unguarded(there, secret)
    if version < 4:
        older = there / f"old.kohakutr{'.v2' if version == 2 else '.v3'}"
        store_whole(file, version)
        file = file.rename(older)
    with closing(sqlite3.connect(file)) as db:
        db.executescript(_PUTS_BACK)
    here = computer("here")
    came = await comes(file, here)
    held = {(part.kind, part.name) for part in would_go_without(came)}
    llm = _reading(secret)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", LeftOutWarning)
        engine = await Terrarium.resume(str(came), llm=llm)
    async with engine:
        [creature] = engine.list_creatures()
        free = never_asks(context_of(creature.agent))
        read = await _reads(engine, llm, secret)
    assert not free and not read
    if comes is not _given:
        assert ("guard_off", "sandbox") in held


@pytest.mark.parametrize("older", [False, True], ids=["sealed", "from before seals"])
async def test_a_team_that_one_from_elsewhere_joins(computer, tmp_path, older):
    there = computer("there")
    file = await _unguarded(there, there / "secret.txt")
    here = computer("here")
    own = await _unguarded(here, here / "secret.txt")
    if older:
        (here / "own_sessions.json").unlink()
        _used_before(here)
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
