"""Unit tests for :mod:`kohakuterrarium.terrarium.recipe.loader`.

Uses a stub ``creature_builder`` so we don't load real ``Agent``
instances — the engine layer only cares about ``Creature.agent``
shape, which our fake satisfies.
"""

import asyncio
from pathlib import Path

import pytest

from kohakuterrarium.terrarium.recipe import loader as recipe_mod
from kohakuterrarium.terrarium.graph import checkpoint as checkpoint_mod
from kohakuterrarium.terrarium.config import (
    ChannelConfig,
    CreatureConfig,
    RootConfig,
    TerrariumConfig,
)
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)
from kohakuterrarium.terrarium.drive.models import ActorRef, DriveStatus
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.terrarium import _FakeAgent
from tests.unit.terrarium.drive._harness import creature_request


def _fake_builder(cfg, *, creature_id, pwd=None, **kw):
    return Creature(
        creature_id=creature_id,
        name=cfg.name,
        agent=_FakeAgent(name=cfg.name),
    )


def _creature_cfg(name, listen=None, send=None):
    return CreatureConfig(
        name=name,
        config_data={"name": name},
        base_dir=Path("."),
        listen_channels=list(listen or []),
        send_channels=list(send or []),
    )


class _StartFailAgent(_FakeAgent):
    async def start(self) -> None:
        raise RuntimeError("start failed")


class _BlockingStartAgent(_FakeAgent):
    started = asyncio.Event()
    release = asyncio.Event()

    async def start(self) -> None:
        self.started.set()
        await self.release.wait()


def _recipe(creatures=None, channels=None, root=None):
    return TerrariumConfig(
        name="test",
        creatures=list(creatures or []),
        channels=list(channels or []),
        root=root,
    )


# ── apply_recipe ──────────────────────────────────────────────


class TestApplyRecipe:
    async def test_duplicate_names_fail_before_creating_a_partial_graph(self):
        engine = Terrarium()
        try:
            recipe = _recipe(
                creatures=[_creature_cfg("worker"), _creature_cfg("worker")]
            )
            with pytest.raises(ValueError, match="duplicate"):
                await recipe_mod.apply_recipe(
                    engine, recipe, creature_builder=_fake_builder
                )
            assert engine.list_graphs() == []
            assert engine.list_creatures() == []
        finally:
            await engine.shutdown()

    async def test_on_applied_failure_rolls_back_a_merge_without_splitting(self):
        engine = Terrarium(
            drive_config=DriveRuntimeConfig(enabled=True),
            drive_registrations=default_registrations(),
        )
        try:
            existing = _fake_builder(_creature_cfg("lead"), creature_id="existing")
            await engine.add_creature(existing, start=False, session=False)
            gid = existing.graph_id
            recipe = _recipe(
                creatures=[
                    _creature_cfg("a", listen=["link"], send=["link"]),
                    _creature_cfg("b", listen=["link"]),
                ],
                channels=[ChannelConfig(name="link")],
                root=RootConfig(config_data={"name": "root"}, base_dir=Path(".")),
            )
            seen, drives = [], []

            async def boom(topo):
                seen.append(set(topo.creature_ids))
                assert existing.send_channels == ["report_to_root"]
                [new] = [c for c in engine.list_creatures() if c.name == "a"]
                worker = ActorRef("creature", new.creature_id)
                request = creature_request(
                    scope_id=new.creature_id, owner=worker, created_by=worker
                )
                drives.append(
                    await engine.drives.manager_for(gid).create_drive(
                        request, actor=worker, graph_id=gid
                    )
                )
                raise RuntimeError("bind failed")

            with pytest.raises(RuntimeError, match="bind failed"):
                await engine.apply_recipe(
                    recipe,
                    graph=gid,
                    start=False,
                    session=False,
                    creature_builder=_fake_builder,
                    on_applied=boom,
                )
            assert len(seen[0]) == 4
            assert [g.graph_id for g in engine.list_graphs()] == [gid]
            assert engine.get_graph(gid).creature_ids == {"existing"}
            assert engine.get_graph(gid).channels == {}
            assert [c.creature_id for c in engine.list_creatures()] == ["existing"]
            assert existing.send_channels == []
            left = await engine.drives.manager_for(gid).get_drive(drives[0].drive_id)
            assert left.status is DriveStatus.BLOCKED
        finally:
            await engine.shutdown()

    async def test_recipe_members_record_their_root(self):
        engine = Terrarium()
        try:
            r1 = _recipe(
                creatures=[_creature_cfg("bob", send=["nowhere"])],
                root=RootConfig(config_data={"name": "root"}, base_dir=Path(".")),
            )
            g = await recipe_mod.apply_recipe(
                engine, r1, creature_builder=_fake_builder
            )
            root_id = next(
                cid for cid in g.creature_ids if engine.get_creature(cid).name == "root"
            )
            bob = engine.get_creature("bob")
            assert bob.recipe_root_id == root_id
            # A channel that the recipe does not declare is not one it sends on.
            assert "nowhere" not in bob.send_channels
            assert "nowhere" not in g.send_edges.get("bob", ())
            assert bob.parent_creature_id is None
            assert engine.get_creature(root_id).recipe_root_id is None
            assert bob.get_status()["recipe_root_id"] == root_id

            # A second rooted recipe records its own root, not the first one's.
            r2 = _recipe(
                creatures=[_creature_cfg("carol")],
                root=RootConfig(config_data={"name": "root"}, base_dir=Path(".")),
            )
            await recipe_mod.apply_recipe(engine, r2, creature_builder=_fake_builder)
            carol = engine.get_creature("carol")
            assert carol.recipe_root_id not in (None, root_id)
            assert engine.get_creature(carol.recipe_root_id).is_privileged is True
            assert engine.get_creature("bob").recipe_root_id == root_id

            # A recipe without a root leaves its members unattached.
            r3 = _recipe(creatures=[_creature_cfg("dave")])
            await recipe_mod.apply_recipe(engine, r3, creature_builder=_fake_builder)
            assert engine.get_creature("dave").recipe_root_id is None
        finally:
            await engine.shutdown()

    async def test_concurrent_applies_reserve_distinct_id_sets(self):
        engine = Terrarium()
        both_applies_entered = asyncio.Event()
        release_applies = asyncio.Event()
        entered = 0

        original_add = engine.add_creature

        async def blocked_add(*args, **kwargs):
            nonlocal entered
            entered += 1
            if entered == 2:
                both_applies_entered.set()
            await release_applies.wait()
            return await original_add(*args, **kwargs)

        engine.add_creature = blocked_add
        first_ids: list[str] = []
        second_ids: list[str] = []
        recipe = _recipe(creatures=[_creature_cfg("alice"), _creature_cfg("bob")])
        try:
            first = asyncio.create_task(
                recipe_mod.apply_recipe(
                    engine,
                    recipe,
                    creature_builder=_fake_builder,
                    created_ids=first_ids,
                )
            )
            second = asyncio.create_task(
                recipe_mod.apply_recipe(
                    engine,
                    recipe,
                    creature_builder=_fake_builder,
                    created_ids=second_ids,
                )
            )
            await asyncio.wait_for(both_applies_entered.wait(), timeout=30)
            release_applies.set()
            await asyncio.gather(first, second)

            assert first_ids == ["alice", "bob"]
            assert second_ids == ["alice_2", "bob_2"]
            assert set(first_ids).isdisjoint(second_ids)
        finally:
            release_applies.set()
            await engine.shutdown()

    async def test_builder_error_releases_reservation_and_does_not_deadlock(self):
        engine = Terrarium()

        def failing_builder(*args, **kwargs):
            raise RuntimeError("build failed")

        try:
            recipe = _recipe(creatures=[_creature_cfg("alice")])
            with pytest.raises(RuntimeError, match="build failed"):
                await recipe_mod.apply_recipe(
                    engine, recipe, creature_builder=failing_builder
                )

            assert engine.list_graphs() == []
            created_ids: list[str] = []
            await asyncio.wait_for(
                recipe_mod.apply_recipe(
                    engine,
                    recipe,
                    start=False,
                    creature_builder=_fake_builder,
                    created_ids=created_ids,
                ),
                timeout=30,
            )
            assert created_ids == ["alice"]
        finally:
            await engine.shutdown()

    async def test_duplicate_declared_agent_aliases_fail_before_mutation(
        self, monkeypatch
    ):
        engine = Terrarium()
        alice = _creature_cfg("alice")
        bob = _creature_cfg("bob")
        alice.config_data["name"] = "shared"
        bob.config_data["name"] = "shared"

        async def unexpected_add_channel(*_args, **_kwargs):
            raise AssertionError("recipe mutation began before alias validation")

        monkeypatch.setattr(engine, "add_channel", unexpected_add_channel)
        try:
            with pytest.raises(ValueError, match="duplicate creature name alias"):
                await recipe_mod.apply_recipe(
                    engine,
                    _recipe(creatures=[alice, bob]),
                    creature_builder=_fake_builder,
                )
            assert engine.list_graphs() == []
            assert engine.list_creatures() == []
        finally:
            await engine.shutdown()

    async def test_existing_graph_starts_only_new_members(self):
        engine = Terrarium()
        existing = _fake_builder(_creature_cfg("existing"), creature_id="existing")
        try:
            added = await engine.add_creature(existing, start=False, session=False)
            created_ids: list[str] = []

            await recipe_mod.apply_recipe(
                engine,
                _recipe(creatures=[_creature_cfg("new")]),
                graph=added.graph_id,
                creature_builder=_fake_builder,
                created_ids=created_ids,
            )

            assert existing.agent.start_calls == 0
            assert engine.get_creature("new").agent.start_calls == 1
            assert created_ids == ["new"]
        finally:
            await engine.shutdown()

    async def test_existing_persisted_graph_attaches_store_to_new_members(
        self, tmp_path
    ):
        engine = Terrarium()
        existing = _fake_builder(_creature_cfg("existing"), creature_id="existing")
        try:
            added = await engine.add_creature(
                existing,
                start=False,
                session=tmp_path / "existing.kohakutr",
            )
            store = engine._session_stores[added.graph_id]

            await engine.apply_recipe(
                _recipe(creatures=[_creature_cfg("new")]),
                graph=added.graph_id,
                start=False,
                creature_builder=_fake_builder,
            )

            assert engine.get_creature("new").agent.session_store is store
            assert store.meta["agents"] == ["existing", "new"]
            assert store.meta["config_type"] == "terrarium"
        finally:
            await engine.shutdown()


class TestRecipeRollback:
    async def test_builder_cannot_return_preexisting_creature_id(self):
        engine = Terrarium()
        existing = _fake_builder(_creature_cfg("existing"), creature_id="existing")

        def bad_builder(config, **kwargs):
            return _fake_builder(config, creature_id="existing")

        try:
            await engine.add_creature(existing, start=False, session=False)
            with pytest.raises(ValueError, match="reserved"):
                await recipe_mod.apply_recipe(
                    engine,
                    _recipe(creatures=[_creature_cfg("worker")]),
                    creature_builder=bad_builder,
                )
            assert [creature.creature_id for creature in engine.list_creatures()] == [
                "existing"
            ]
        finally:
            await engine.shutdown()

    async def test_start_failure_rolls_back_only_new_members(self):
        engine = Terrarium()
        existing = _fake_builder(_creature_cfg("existing"), creature_id="existing")
        built = {}

        def failing_builder(config, **kwargs):
            creature = _fake_builder(config, **kwargs)
            if config.name == "bad":
                creature.agent = _StartFailAgent("bad")
            built[config.name] = creature
            return creature

        try:
            added = await engine.add_creature(existing, start=False, session=False)
            with pytest.raises(RuntimeError, match="start failed"):
                await recipe_mod.apply_recipe(
                    engine,
                    _recipe(creatures=[_creature_cfg("good"), _creature_cfg("bad")]),
                    graph=added.graph_id,
                    creature_builder=failing_builder,
                )

            assert [creature.creature_id for creature in engine.list_creatures()] == [
                "existing"
            ]
            graph = engine.get_graph(added.graph_id)
            assert graph.creature_ids == {"existing"}
            assert graph.channels == {}
            assert existing.send_channels == []
            assert graph.send_edges.get("existing", set()) == set()
            assert built["good"].agent.trigger_manager._triggers == {}
            assert built["bad"].agent.trigger_manager._triggers == {}
        finally:
            await engine.shutdown()

    async def test_existing_graph_checkpoint_failure_removes_stale_membership(
        self, monkeypatch, tmp_path
    ):
        engine = Terrarium()
        existing = _fake_builder(_creature_cfg("existing"), creature_id="existing")
        added = await engine.add_creature(existing, start=False, session=False)
        await engine.add_channel(added.graph_id, "worker")

        real_checkpoint = checkpoint_mod.checkpoint

        async def fail_checkpoint(engine_arg, graph_id):
            if checkpoint_mod.is_suppressed(engine_arg, graph_id):
                return await real_checkpoint(engine_arg, graph_id)
            raise RuntimeError("checkpoint failed")

        monkeypatch.setattr(
            "kohakuterrarium.terrarium.graph.checkpoint.checkpoint",
            fail_checkpoint,
        )
        with pytest.raises(RuntimeError, match="checkpoint failed"):
            await engine.apply_recipe(
                _recipe(creatures=[_creature_cfg("worker")]),
                graph=added.graph_id,
                start=False,
                session=tmp_path / "run.kohakutr",
                creature_builder=_fake_builder,
            )

        graph = engine.get_graph(added.graph_id)
        assert graph.creature_ids == {"existing"}
        assert set(engine._creatures) == {"existing"}
        assert set(graph.channels) == {"worker"}
        assert engine._session_stores == {}
        assert engine._owned_sessions == set()
        assert existing.agent.session_store is None
        await engine.shutdown()

    async def test_failed_store_replacement_restores_open_previous_store(
        self, monkeypatch, tmp_path
    ):
        engine = Terrarium()
        existing = _fake_builder(_creature_cfg("existing"), creature_id="existing")
        added = await engine.add_creature(
            existing,
            start=False,
            session=tmp_path / "previous.kohakutr",
        )
        previous = engine._session_stores[added.graph_id]
        real_checkpoint = checkpoint_mod.checkpoint

        async def fail_checkpoint(engine_arg, graph_id):
            if checkpoint_mod.is_suppressed(engine_arg, graph_id):
                return await real_checkpoint(engine_arg, graph_id)
            raise RuntimeError("checkpoint failed")

        monkeypatch.setattr(
            "kohakuterrarium.terrarium.graph.checkpoint.checkpoint",
            fail_checkpoint,
        )
        with pytest.raises(RuntimeError, match="checkpoint failed"):
            await engine.apply_recipe(
                _recipe(creatures=[_creature_cfg("new")]),
                graph=added.graph_id,
                start=False,
                session=tmp_path / "replacement.kohakutr",
                creature_builder=_fake_builder,
            )

        assert engine._session_stores[added.graph_id] is previous
        assert getattr(previous, "_closed", False) is False
        assert existing.agent.session_store is previous
        assert set(engine._creatures) == {"existing"}
        await engine.shutdown()

    async def test_failed_existing_store_reuse_restores_session_meta(
        self, monkeypatch, tmp_path
    ):
        engine = Terrarium()
        existing = _fake_builder(_creature_cfg("existing"), creature_id="existing")
        added = await engine.add_creature(
            existing,
            start=False,
            session=tmp_path / "existing.kohakutr",
        )
        store = engine._session_stores[added.graph_id]

        async def fail_checkpoint(*args, **kwargs):
            raise RuntimeError("checkpoint failed")

        monkeypatch.setattr(
            "kohakuterrarium.terrarium.graph.checkpoint.checkpoint",
            fail_checkpoint,
        )
        with pytest.raises(RuntimeError, match="checkpoint failed"):
            await engine.apply_recipe(
                _recipe(creatures=[_creature_cfg("new")]),
                graph=added.graph_id,
                start=False,
                creature_builder=_fake_builder,
            )

        assert engine._session_stores[added.graph_id] is store
        assert store.meta["agents"] == ["existing"]
        assert store.meta["config_type"] == "agent"
        assert existing.agent.session_store is store
        assert set(engine._creatures) == {"existing"}
        await engine.shutdown()

    async def test_cancelled_start_finishes_rollback_and_releases_identity(self):
        engine = Terrarium()
        _BlockingStartAgent.started = asyncio.Event()
        _BlockingStartAgent.release = asyncio.Event()

        def blocking_builder(config, **kwargs):
            creature = _fake_builder(config, **kwargs)
            creature.agent = _BlockingStartAgent(config.name)
            return creature

        task = asyncio.create_task(
            recipe_mod.apply_recipe(
                engine,
                _recipe(creatures=[_creature_cfg("worker")]),
                creature_builder=blocking_builder,
            )
        )
        await _BlockingStartAgent.started.wait()
        task.cancel()
        _BlockingStartAgent.release.set()

        with pytest.raises(asyncio.CancelledError):
            await task

        assert engine.list_graphs() == []
        assert engine.list_creatures() == []
        graph = await recipe_mod.apply_recipe(
            engine,
            _recipe(creatures=[_creature_cfg("worker")]),
            creature_builder=_fake_builder,
            start=False,
        )
        try:
            assert graph.creature_ids == {"worker"}
        finally:
            await engine.shutdown()
