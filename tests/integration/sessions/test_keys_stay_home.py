"""The keys in the configs of a team, while its session is saved, given away and opened."""

import asyncio
import json
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from kohakuvault import KVault

from kohakuterrarium.core.config.secrets.home import kept_names
from kohakuterrarium.core.config.types import AgentConfig, ToolConfigItem
from kohakuterrarium.errors import ConflictError
from kohakuterrarium.llm.profiles.api_keys import stored_key
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import resolve_resume_path
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.identity.api_keys import set_key
from kohakuterrarium.studio.node.sessions.letting_go import let_go
from kohakuterrarium.studio.persistence.files.raw import raw_file
from kohakuterrarium.studio.persistence.store import delete_session_files
from kohakuterrarium.studio.persistence.viewer.export import build_export
from kohakuterrarium.studio.sessions.lifecycle import start_creature
from kohakuterrarium.studio.sessions.live import live_sessions
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.sessions.old_sessions import start_in_old_format
from tests.helpers.machines.slow_start import SlowCreature
from tests.helpers.waiting import wait_until

# Each secret of the team, as it must never be in a file that leaves this computer.
IN_FILE = "Key-From-Config-File"
IN_ARGS = "Key-Among-Arguments"
IN_ADDRESS = "Password-In-Address"
IN_OPTIONS = "Key-Typed-On-Page"
IN_TOOL = "Key-Of-A-Tool"
ALL = (IN_FILE, IN_ARGS, IN_ADDRESS, IN_OPTIONS, IN_TOOL)
# What the provider of a package keeps on an answer for itself, and what one of KT does.
ACCOUNT = "mira@example.com"
OF_KT = {"_kt_message_phases": [["z", 1], {"phase": "final", "length": 5}]}
KEPT = {"_kt_a_turn": {"z": 1, "account": ACCOUNT}, "reasoning": "short"} | OF_KT


class _KeepsNotes(ScriptedLLM):
    last_assistant_extra_fields = KEPT


def _answers(path: Path) -> list[dict]:
    """The fields that the answers in the file have beside their words, in their order."""
    store = SessionStore.open_readonly(path)
    try:
        saved = store.load_conversation("ann")
        told = [e["message"] for e in store.get_events("ann") if "message" in e]
    finally:
        store.close(update_status=False)
    return [
        {key: one[key] for key in one if key in {*KEPT, "_kt_key_order"}}
        for one in (*saved, *told)
        if one["role"] == "assistant"
    ]


PLUGIN = """
from kohakuterrarium.modules.plugin.base import BasePlugin


class Search(BasePlugin):
    name = "search"

    def __init__(self, options=None):
        super().__init__()
        self.options = dict(options or {})

    @classmethod
    def option_schema(cls):
        return {"api_key": {"type": "string"}}
"""


def _ann(folder: Path) -> Path:
    folder.mkdir(exist_ok=True)
    (folder / "search.py").write_text(PLUGIN, encoding="utf-8")
    (folder / "config.yaml").write_text(
        "name: ann\nsystem_prompt: You are ann.\n"
        "mcp_servers:\n"
        "  - {name: notes, command: no-such-program, env: {NOTES: '${NOTES_KEY}'}}\n"
        "plugins:\n"
        "  - {name: search, type: custom, module: ./search.py, class: Search}\n",
        encoding="utf-8",
    )
    return folder


def _bob() -> AgentConfig:
    return AgentConfig(
        name="bob",
        system_prompt="You are bob.",
        tools=[ToolConfigItem(name="read", options={"api_key": IN_TOOL})],
        mcp_servers=[
            {
                "name": "mail",
                "command": "no-such-program",
                "args": ["--token", IN_ARGS, "--port", "8080"],
            },
            {"name": "shop", "url": f"http://bob:{IN_ADDRESS}@127.0.0.1:9/mcp"},
        ],
    )


def _secrets_of(engine) -> dict[str, str]:
    team = {one.name: one.agent for one in engine.list_creatures()}
    mail, shop = team["bob"].config.mcp_servers
    return {
        "file": team["ann"].config.mcp_servers[0]["env"]["NOTES"],
        "options": team["ann"].plugin_options.get("search").get("api_key", ""),
        "tool": next(t for t in team["bob"].config.tools if t.name == "read").options[
            "api_key"
        ],
        "args": mail["args"][1],
        "address": shop["url"],
    }


HERE = {
    "file": IN_FILE,
    "options": IN_OPTIONS,
    "tool": IN_TOOL,
    "args": IN_ARGS,
    "address": f"http://bob:{IN_ADDRESS}@127.0.0.1:9/mcp",
}


def _rows(file: bytes) -> bytes:
    """All that the tables of a session file hold. In the file itself a long value is cut
    into pages, a secret in it too."""
    if not file.startswith(b"SQLite format 3"):
        return b""
    with closing(sqlite3.connect(":memory:")) as db:
        # Read as a file without a write-ahead log, which memory cannot have.
        db.deserialize(file[:18] + b"\x01\x01" + file[20:])
        names = db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        rows = [
            row for (name,) in names for row in db.execute(f'SELECT * FROM "{name}"')
        ]
    values = (value for row in rows for value in row)
    return b"\n".join(v if isinstance(v, bytes) else str(v).encode() for v in values)


def _found_in(*files: Path) -> set[str]:
    read = [file.read_bytes() for file in files if file.is_file()]
    data = b"".join([*read, *map(_rows, read)])
    return {secret for secret in ALL if secret.encode() in data}


def _taken_away(path: Path, target: Path) -> Path:
    given = raw_file(path)
    try:
        target.write_bytes(b"".join(given.pieces))
    finally:
        given.close()
    return target


async def _saved_team(tmp_path: Path) -> Path:
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        one = await engine.add_creature(
            _ann(tmp_path / "ann"), llm=_KeepsNotes(["hello"]), pwd=str(tmp_path)
        )
        await engine.add_creature(
            _bob(), llm=ScriptedLLM([]), pwd=str(tmp_path), graph=one.graph_id
        )
        one.agent.plugin_options.set("search", {"api_key": IN_OPTIONS})
        await one.run("hello ann")
        assert _secrets_of(engine) == HERE
    (path,) = (tmp_path / "sessions").glob("*.kohakutr")
    return path


def _told(path: Path) -> dict[str, dict]:
    store = SessionStore.open_readonly(path)
    try:
        events = [e for name in ("ann", "bob") for e in store.get_events(name)]
    finally:
        store.close(update_status=False)
    return {e["key"]: e for e in events if e.get("kind") == "key_missing"}


async def _opened(path: Path, tmp_path: Path) -> dict[str, str]:
    """The secrets of the team in the file, once its user allowed all of it."""
    engine = await Terrarium.resume(str(path), pwd=str(tmp_path), use_all_parts=True)
    async with engine:
        return _secrets_of(engine)


async def test_a_session_travels_without_the_keys_of_its_team(tmp_path, monkeypatch):
    monkeypatch.setenv("NOTES_KEY", IN_FILE)
    path = await _saved_team(tmp_path)
    assert _found_in(*path.parent.rglob("*")) == set()
    assert "mail" in json.dumps(read_session_meta(path), default=str)

    # On this computer nothing is missing, and the config file counts as it is now.
    assert await _opened(path, tmp_path) == HERE
    monkeypatch.setenv("NOTES_KEY", "Key-After-A-Change")
    assert await _opened(path, tmp_path) == HERE | {"file": "Key-After-A-Change"}
    assert _told(path) == {}

    # Somebody else gets the file, but neither the folder of ann nor the key store.
    away = tmp_path / "away"
    away.mkdir()
    theirs = _taken_away(path, away / path.name)
    # What a provider keeps for itself stays here, where its prompt cache needs it.
    here, there = _answers(path), _answers(theirs)
    assert here and all(one == KEPT for one in here)
    public = {key: KEPT[key] for key in ("reasoning", *OF_KT)}
    assert len(there) == len(here) and all(one == public for one in there)
    assert [json.dumps(one) for one in there] == [
        json.dumps({key: one[key] for key in one if key in public}) for one in here
    ]
    data = theirs.read_bytes()
    assert ACCOUNT.encode() not in data + _rows(data)
    store = SessionStore.open_readonly(path)
    try:
        assert ACCOUNT not in build_export(store, "ann", "jsonl", None)[1]
    finally:
        store.close(update_status=False)
    shutil.move(tmp_path / "ann", tmp_path / "ann-elsewhere")
    monkeypatch.setenv("KT_CONFIG_DIR", str(away / "kt"))
    nothing = {"file": "", "options": "", "tool": "", "args": ""}
    nothing["address"] = "http://127.0.0.1:9/mcp"
    assert await _opened(theirs, tmp_path) == nothing
    told = _told(theirs)
    assert {key: "options" in note for key, note in told.items()} == {
        "mcp_servers.notes.env.NOTES": False,
        "search.api_key": True,
        "tools.read.options.api_key": False,
        "mcp_servers.mail.args.1": False,
        "mcp_servers.shop.url": False,
    }

    # What the lines say to do works, and stays so.
    commands = {key: note.get("command", "").split() for key, note in told.items()}
    set_key(commands["tools.read.options.api_key"][-1], "Their-Own-Key")
    set_key(commands["mcp_servers.notes.env.NOTES"][-1], "Their-Notes-Key")
    expected = nothing | {"tool": "Their-Own-Key", "file": "Their-Notes-Key"}
    assert await _opened(theirs, tmp_path) == expected
    assert await _opened(theirs, tmp_path) == expected


def _break(path: Path) -> None:
    data = bytearray(path.read_bytes())
    data[:100] = bytes(100)
    path.write_bytes(data)


def _at_work(path: Path) -> None:
    live_sessions().add(
        path, session_id="other", session_dir=str(path.parent), boot_id="now"
    )


@pytest.mark.parametrize(
    ("place", "change"),
    [
        ("sessions", None),
        ("sessions", _break),
        ("config/users/7/sessions", None),
        ("config/resume/0123", None),
        ("anywhere", _at_work),
    ],
)
async def test_a_key_goes_with_the_last_session_that_needs_it(
    tmp_path, monkeypatch, place, change
):
    """a session and its copy: the first one is deleted, then the copy → the same team
    starts anew."""
    monkeypatch.setenv("NOTES_KEY", IN_FILE)
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    set_key("openai", "Key-Of-The-User")
    path = await _saved_team(tmp_path)
    names = kept_names()
    assert {stored_key(name) for name in names} == {*HERE.values()} - {IN_FILE}
    copy = tmp_path / place / "copy.kohakutr"
    copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(path, copy)
    if change is not None:
        change(copy)

    assert delete_session_files(path.stem, path.parent)
    assert kept_names() == names
    assert delete_session_files(copy.stem, copy.parent)
    assert live_sessions().get(copy) is None, "nor is it brought back"
    assert kept_names() == set() and stored_key("openai") == "Key-Of-The-User"

    assert await _opened(await _saved_team(tmp_path), tmp_path) == HERE


async def test_a_start_that_is_taken_back_leaves_no_key(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    snail = SlowCreature(tmp_path / "snail", "snail")
    config = _bob()
    config.plugins = [
        {
            "name": "slow",
            "type": "custom",
            "module": str(snail.folder / "slow.py"),
            "class": "Slow",
        }
    ]
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        service = LocalTerrariumService(engine)
        starting = asyncio.create_task(start_creature(service, config=config))
        await wait_until(snail.is_halfway, what="the start")
        assert kept_names()
        await let_go(service, [*(tmp_path / "sessions").glob("*.kohakutr")])
        with pytest.raises(ConflictError, match="deleted"):
            await starting
    assert kept_names() == set()


def _as_earlier_kt_wrote_it(path: Path) -> None:
    """Put the secrets back into the rows of a closed session."""
    meta = KVault(str(path), table="meta")
    state = KVault(str(path), table="state")
    for table in (meta, state):
        table.enable_auto_pack()
    manifest = meta["live_graph_manifest"]
    for one in manifest["creatures"]:
        config = one["config_snapshot"]
        servers = {server["name"]: server for server in config["mcp_servers"]}
        if one["name"] == "ann":
            servers["notes"]["env"]["NOTES"] = "Key-Of-Last-Year"
            continue
        servers["mail"]["args"][1] = IN_ARGS
        servers["shop"]["url"] = HERE["address"]
        next(t for t in config["tools"] if t["name"] == "read")["options"] = {
            "api_key": IN_TOOL
        }
    meta["live_graph_manifest"] = manifest
    state["ann:plugin_options"] = {"search": {"api_key": IN_OPTIONS}}
    meta.close()
    state.close()


@pytest.mark.parametrize("older_format", [False, True])
async def test_the_keys_in_an_older_file_are_not_given_away(
    tmp_path, monkeypatch, older_format
):
    if older_format:
        start_in_old_format(monkeypatch)
    monkeypatch.setenv("NOTES_KEY", IN_FILE)
    path = await _saved_team(tmp_path)
    _as_earlier_kt_wrote_it(path)
    in_old_file = {IN_ARGS, IN_ADDRESS, IN_OPTIONS, IN_TOOL}
    assert _found_in(path) == in_old_file
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "new-kt"))

    # Looking at it and taking a copy shows none, and leaves the file as it is.
    before = path.read_bytes()
    shown = json.dumps(read_session_meta(path), default=str)
    view = SessionReadView(path)
    shown += json.dumps(view.get("meta", "live_graph_manifest"), default=str)
    shown += json.dumps(view.get("state", "ann:plugin_options"))
    view.close()
    assert not [secret for secret in in_old_file if secret in shown]
    copy = _taken_away(path, tmp_path / "copy.kohakutr")
    assert _found_in(copy) == set()
    assert ACCOUNT.encode() in _rows(path.read_bytes())
    assert ACCOUNT.encode() not in copy.read_bytes() + _rows(copy.read_bytes())
    assert path.read_bytes() == before

    # Opening it keeps them here, also those of servers that wait for the user's yes;
    # the config file gives its own key as it is now.
    async with await Terrarium.resume(str(path), pwd=str(tmp_path)) as engine:
        assert not any(one.agent.config.mcp_servers for one in engine.list_creatures())
    assert await _opened(path, tmp_path) == HERE
    assert await _opened(path, tmp_path) == HERE
    now = resolve_resume_path(path)
    assert _told(now) == {}
    assert _found_in(_taken_away(now, tmp_path / "later.kohakutr")) == set()
    if older_format:
        assert (path.read_bytes(), _found_in(now)) == (before, set())


@pytest.mark.skipif(os.name == "nt", reason="Windows has no such permissions")
async def test_a_key_store_that_cannot_be_written_stops_no_session(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("NOTES_KEY", IN_FILE)
    home = tmp_path / "read-only"
    home.mkdir()
    home.chmod(0o500)
    monkeypatch.setenv("KT_CONFIG_DIR", str(home))
    path = await _saved_team(tmp_path)
    assert _found_in(path) == set()
