"""A graph checkpoint that cannot be written is told, and one is read cheaply."""

import asyncio

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.graph import checkpoint, manifest
from kohakuterrarium.testing.llm import ScriptedLLM

WAIT = 20.0


async def _creature(engine, name, **kwargs):
    creature = await engine.add_creature(
        AgentConfig(name=name, system_prompt="plain"),
        creature_id=name,
        io="headless",
        **kwargs,
    )
    creature.agent.llm = creature.agent.controller.llm = ScriptedLLM(["one", "two"])
    await creature.wait_restoration_ready()
    return creature


async def _say(creature, text):
    """Run one turn and wait until the creature is between turns again."""
    await creature.run(text, timeout=WAIT)
    async with asyncio.timeout(WAIT):
        while creature.agent.is_processing:
            await asyncio.sleep(0)


async def test_a_change_of_one_team_holds_back_only_its_own_record(tmp_path):
    async with Terrarium(session_dir=tmp_path) as engine:
        alice = await _creature(engine, "alice")
        bob = await _creature(engine, "bob")
        begun, done = asyncio.Event(), asyncio.Event()

        async def change():
            with checkpoint.suppress(engine, alice):
                begun.set()
                await done.wait()
                return await checkpoint.checkpoint(engine, alice.graph_id)

        changing = asyncio.create_task(change())
        await begun.wait()
        assert await checkpoint.checkpoint(engine, bob.graph_id)
        assert not await checkpoint.checkpoint(engine, alice.graph_id)
        done.set()
        assert not await changing
        assert await checkpoint.checkpoint(engine, alice.graph_id)


async def test_a_failed_early_save_is_reported_by_the_checkpoint(tmp_path, monkeypatch):
    async with Terrarium(session_dir=tmp_path) as engine:
        alice = await _creature(engine, "alice")
        await _say(alice, "hello")
        store = alice.agent.session_store

        def refuse(*_args, **_kwargs):
            raise OSError("disk full")

        with monkeypatch.context() as patch:
            patch.setattr(store, "checkpoint", refuse)
            patch.setattr(store, "checkpoint_soon", refuse)
            await checkpoint.save_beside(engine, alice.graph_id)
            with pytest.raises(manifest.GraphManifestPersistenceError, match="full"):
                await checkpoint.checkpoint(engine, alice.graph_id)
        assert await checkpoint.checkpoint(engine, alice.graph_id)


def test_a_manifest_is_loaded_without_a_scan_of_the_log(tmp_path, monkeypatch):
    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        assert manifest.load_manifest(store) is None
        store.meta[manifest.MANIFEST_KEY] = None
        assert manifest.load_manifest(store) is None
        monkeypatch.setattr(
            store, "discover_agents_from_events", lambda: pytest.fail("scanned")
        )
        store.meta[manifest.MANIFEST_KEY] = {"kind": "other"}
        with pytest.raises(manifest.GraphManifestError):
            manifest.load_manifest(store)
    finally:
        store.close(update_status=False)
