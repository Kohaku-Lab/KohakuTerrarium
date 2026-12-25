"""KT with its folder on a network share, which this computer only pretends to have."""

from contextlib import closing

import pytest
from kohakuvault.errors import DatabaseBusy

from kohakuterrarium.errors import ComputerRefusedError
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.search.index_files import index_file
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle import tables
from kohakuterrarium.session.vault.read import has_wal
from kohakuterrarium.studio.persistence.session_index import (
    close_session_index,
    get_session_index_default,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.utils.file import computer, share
from tests.helpers.system.other_process import run_elsewhere

# A commit that ends in the middle, with a part of it in the file already.
CUT_OFF = """
import os, sqlite3, sys
db = sqlite3.connect(sys.argv[1], isolation_level=None)
db.execute("PRAGMA cache_size = 5")
db.execute("BEGIN")
db.execute("CREATE TABLE cut_off(row)")
db.executemany("INSERT INTO cut_off VALUES(?)", [("x" * 900,)] * 3000)
os._exit(0)
"""


def _said_in(file):
    with closing(SessionStore.open_readonly(file)) as store:
        events = store.get_resumable_events("a")
    return str([e["content"] for e in events if e["type"] == "user_message"])


async def test_a_session_moves_to_a_share_and_goes_on_there(tmp_path, monkeypatch):
    """Faults: the write-ahead log on a share, where it waits for half a minute at a
    time; a file that keeps it from before; the index of the sessions on the share; a
    session that nobody can open after a kill, or a part of a commit in what is read; a
    refusal where the files work; "database is locked" where they do not."""
    creature, home = tmp_path / "creature", tmp_path / "home"
    creature.mkdir()
    (creature / "config.yaml").write_text("name: a\nsystem_prompt: hello\n", "utf-8")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "here"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "here"))

    async with Terrarium(session_dir=home) as engine:
        made = await engine.add_creature(str(creature), llm=ScriptedLLM(["one"]))
        await made.agent.run("an apple")
    [file] = home.glob("*.kohakutr")
    assert has_wal(file)

    real = share.file_system
    monkeypatch.setattr(
        share,
        "file_system",
        lambda path: "nfs4" if path.is_relative_to(home) else real(path),
    )
    engine = await Terrarium.resume(str(file), llm=ScriptedLLM(["two"]))
    try:
        [back] = engine.list_creatures()
        await back.agent.run("a pear")
        assert not has_wal(file) and not list(home.glob("*-wal"))
        said = [m["content"] for m in back.agent.controller.conversation.to_messages()]
        assert {"an apple", "one", "a pear", "two"} <= set(map(str, said))

        index = get_session_index_default(home)
        assert [row["filename"] for row in index.rows()] == [file.name]
        assert index.path_of(file.name) == file
        for kept in (index.path, index_file(file)):
            assert (tmp_path / "here").resolve() in share.Path(kept).resolve().parents
    finally:
        close_session_index()
        await engine.shutdown()

    # KT was killed there in the middle of a commit.
    journal = home / f"{file.name}-journal"
    for look in (read_session_meta, _said_in):
        run_elsewhere(CUT_OFF, file)
        assert journal.stat().st_size
        before = look(file)
        assert before and not journal.exists() and look(file) == before
    run_elsewhere(CUT_OFF, file)
    engine = await Terrarium.resume(str(file), llm=ScriptedLLM(["still here"]))
    try:
        [back] = engine.list_creatures()
        await back.agent.run("a plum")
    finally:
        await engine.shutdown()
    assert "a plum" in _said_in(file)

    # A share that cannot lock files is told by the database that fails there.
    monkeypatch.setattr(computer, "can_lock", lambda folder: False)
    engine = await Terrarium.resume(str(file), llm=ScriptedLLM(["three"]))
    await engine.shutdown()

    def locked(*_, **__):
        raise DatabaseBusy("SQLite error: database is locked")

    monkeypatch.setattr(tables, "Vault", locked)
    with pytest.raises(ComputerRefusedError) as refused:
        await Terrarium.resume(str(file), llm=ScriptedLLM(["four"]))
    assert refused.value.code == "no_locks" and str(home) in str(refused.value)
