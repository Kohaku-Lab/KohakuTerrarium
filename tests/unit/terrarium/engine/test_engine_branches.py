"""Branch-coverage tests for the engine-side helper modules:
``resume``, ``root``, ``observer``, ``config``, ``recipe``, ``wire``,
``channel_lifecycle`` and ``creature_ops`` — the defensive arms and
rarely-hit paths the happy-path suites don't reach.

All engine flows run through a real :class:`Terrarium` via
``TestTerrariumBuilder`` so the asserted side effects are real.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.terrarium.config import CreatureConfig, TerrariumConfig
from kohakuterrarium.terrarium.creature import ops as co
from kohakuterrarium.terrarium.recipe import loader as recipe_mod
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder, _FakeAgent
from kohakuterrarium.terrarium.creature.host import Creature

# ---------------------------------------------------------------------------
# root.assign_root_to — defensive None branches
# ---------------------------------------------------------------------------


class TestRecipeBranches:

    async def test_apply_recipe_skips_undeclared_send_channel(self):
        """A recipe creature whose ``send_channels`` names a channel
        that was never declared is wired skipping that channel — no
        crash, the creature still lands in the graph."""

        cfg = TerrariumConfig(
            name="t",
            creatures=[
                CreatureConfig(
                    name="alice",
                    config_data={"name": "alice"},
                    base_dir=Path("."),
                    listen_channels=[],
                    send_channels=["never_declared"],
                )
            ],
            channels=[],
        )
        engine_holder = {}

        def _fake_builder(c, *, creature_id=None, pwd=None, **_):
            agent = _FakeAgent(name=c.name)
            agent.config = SimpleNamespace(name=c.name)
            return Creature(
                creature_id=creature_id or c.name,
                name=c.name,
                agent=agent,
                config=c,
            )

        t = await TestTerrariumBuilder().build()
        engine_holder["t"] = t
        try:
            graph = await recipe_mod.apply_recipe(
                t, cfg, creature_builder=_fake_builder
            )
            # alice landed in the graph; the undeclared send channel was
            # silently skipped (not added to her send_channels).
            assert "alice" in graph.creature_ids
            assert "never_declared" not in t.get_creature("alice").send_channels
        finally:
            await t.shutdown()


# ---------------------------------------------------------------------------
# creature_ops.wire_creature_on_engine — the engine-level wire primitive
# ---------------------------------------------------------------------------


class TestWireCreatureOnEngine:

    async def test_wire_root_keyword_resolves_to_privileged_creature(self):
        """``creature_id='root'`` resolves to the graph's privileged
        creature."""
        t = await (
            TestTerrariumBuilder().with_creature("root").with_channel("chat").build()
        )
        t.get_creature("root").is_privileged = True
        try:
            gid = t.get_creature("root").graph_id
            co.wire_creature_on_engine(t, gid, "root", "chat", "listen")
            assert "chat" in t.get_creature("root").listen_channels
        finally:
            await t.shutdown()

    async def test_wire_root_keyword_without_privileged_raises(self):
        """When no creature in the graph is privileged, the ``root``
        keyword cannot resolve and a ``KeyError`` is raised."""
        t = await (
            TestTerrariumBuilder().with_creature("alice").with_channel("chat").build()
        )
        try:
            gid = t.get_creature("alice").graph_id
            with pytest.raises(KeyError, match="no privileged creature"):
                co.wire_creature_on_engine(t, gid, "root", "chat", "listen")
        finally:
            await t.shutdown()
