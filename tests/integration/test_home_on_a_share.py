"""KT with its folder on a network share, which this computer only pretends to have."""

import pytest
from kohakuvault.errors import DatabaseBusy

from kohakuterrarium.errors import ComputerRefusedError
from kohakuterrarium.session.search.index_files import index_file
from kohakuterrarium.session.store.lifecycle import tables
from kohakuterrarium.session.vault.read import has_wal
from kohakuterrarium.studio.persistence.session_index import (
    close_session_index,
    get_session_index_default,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.utils.file import computer, share


async def test_a_session_moves_to_a_share_and_goes_on_there(tmp_path, monkeypatch):
    """Faults: the write-ahead log on a share, where it waits for half a minute at a
    time; a file that keeps it from before; the index of the sessions on the share; a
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

    # A share that cannot lock files is told by the database that fails there.
    monkeypatch.setattr(computer, "can_lock", lambda folder: False)
    engine = await Terrarium.resume(str(file), llm=ScriptedLLM(["three"]))
    await engine.shutdown()

    def locked(*_, **__):
        raise DatabaseBusy("SQLite error: database is locked")

    monkeypatch.setattr(tables, "KVault", locked)
    with pytest.raises(ComputerRefusedError) as refused:
        await Terrarium.resume(str(file), llm=ScriptedLLM(["four"]))
    assert refused.value.code == "no_locks" and str(home) in str(refused.value)
