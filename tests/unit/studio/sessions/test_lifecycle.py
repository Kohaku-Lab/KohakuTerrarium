"""Starting, naming and leaving a session on a real engine."""

import asyncio
import io
import sys

import pytest

from kohakuterrarium.bootstrap import agent_init as _agent_init
from kohakuterrarium.bootstrap import llm as _bootstrap_llm
from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.terrarium.config import TerrariumConfig
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.graph.identity import GraphNameConflictError
from kohakuterrarium.terrarium.service.service import (
    LocalTerrariumService,
)
from kohakuterrarium.testing.terrarium import (
    TestTerrariumBuilder,
)


class TestStartCreatureLocal:

    async def test_config_input_never_boots(self, monkeypatch, tmp_path):
        console = io.StringIO("typed at the server console\n")
        monkeypatch.setattr(sys, "stdin", console)
        monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
        scripted = ScriptedLLM(["unused"])
        monkeypatch.setattr(
            _bootstrap_llm, "create_llm_provider", lambda *a, **k: scripted
        )
        monkeypatch.setattr(
            _agent_init, "create_llm_provider", lambda *a, **k: scripted
        )
        cdir = tmp_path / "tty"
        cdir.mkdir()
        (cdir / "config.yaml").write_text(
            "name: tty\ninput: {type: cli}\noutput: {type: none}\n", encoding="utf-8"
        )
        engine = Terrarium(session_dir=str(tmp_path / "sessions"))
        svc = LocalTerrariumService(engine)
        try:
            sess = await lifecycle.start_creature(svc, config_path=str(cdir))
            creature = engine.get_creature(sess.creatures[0]["creature_id"])
            assert type(creature.agent.input) is NoneInput
            await asyncio.sleep(0.2)
            assert console.read() == "typed at the server console\n"
        finally:
            await engine.shutdown()


class TestStartTerrarium:

    async def test_autosession_engine_single_store_handle(self, tmp_path, monkeypatch):
        # A second handle to the file would keep Windows from deleting it.
        session_dir = tmp_path / "sessions"
        session_dir.mkdir()
        monkeypatch.setenv("KT_SESSION_DIR", str(session_dir))
        engine = Terrarium(session_dir=str(session_dir))
        svc = LocalTerrariumService(engine)
        cfg = TerrariumConfig(name="solo-terra", creatures=[], channels=[])
        try:
            sess = await lifecycle.start_terrarium(svc, config=cfg)
            sid = sess.session_id
            files = list(session_dir.glob("*.kohakutr"))
            assert [f.name for f in files] == [f"{sid}.kohakutr"]
            store = lifecycle.get_session_store(svc, sid)
            assert store is not None
            assert engine._session_stores[sid] is store
            # Stop closes the single handle; the file is then deletable
            # (on Windows a leaked second handle makes this raise).
            await lifecycle.stop_session(svc, sid)
            files[0].unlink()
        finally:
            await engine.shutdown()


class TestRename:
    async def test_rename_changes_the_shown_name_only(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            c = t.get_creature("alice")
            await lifecycle.rename_creature(svc, "alice", "renamed")
            assert (c.name, c.agent.config.name) == ("renamed", "alice")
            for name in ("renamed", "alice"):
                assert lifecycle.find_creature(t, c.graph_id, name) is c
        finally:
            await t.shutdown()

    async def test_rename_creature_rejects_duplicate_name_in_graph(self):
        t = await (
            TestTerrariumBuilder().with_creature("alice").with_creature("bob").build()
        )
        svc = LocalTerrariumService(t)
        try:
            with pytest.raises(GraphNameConflictError):
                await lifecycle.rename_creature(svc, "bob", "alice")
            assert t.get_creature("bob").name == "bob"
        finally:
            await t.shutdown()


class TestHotPlug:

    async def test_remove_creature_rejects_other_graph(self):
        t = await (
            TestTerrariumBuilder()
            .with_creature("alice")
            .with_creature("bob")
            .with_separate_graphs()
            .build()
        )
        svc = LocalTerrariumService(t)
        try:
            alice = t.get_creature("alice")
            bob = t.get_creature("bob")
            assert alice.graph_id != bob.graph_id
            assert await lifecycle.remove_creature(svc, alice.graph_id, "bob") is None
            assert t.get_creature("alice") is alice
            assert t.get_creature("bob") is bob
        finally:
            await t.shutdown()
