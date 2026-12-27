"""Unit tests for :mod:`kohakuterrarium.terrarium.tools.context`."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium.tools import context as gtc
from kohakuterrarium.terrarium.channels.channels import TERRARIUM_ENGINE_KEY

# ── fakes ──────────────────────────────────────────────────────


class _Creature:
    def __init__(
        self,
        cid,
        *,
        name=None,
        graph_id="g1",
        is_privileged=True,
        parent_creature_id=None,
    ):
        self.creature_id = cid
        self.name = name or cid
        self.graph_id = graph_id
        self.is_privileged = is_privileged
        self.parent_creature_id = parent_creature_id
        self.agent = SimpleNamespace(config=SimpleNamespace(name=name or cid))


class _Engine:
    def __init__(self, creatures=None, graphs=None):
        self._creatures = creatures or {}
        graph_map = graphs or {}
        creature_to_graph = {
            creature_id: graph_id
            for graph_id, graph in graph_map.items()
            for creature_id in graph.creature_ids
        }
        self._topology = SimpleNamespace(
            graphs=graph_map, creature_to_graph=creature_to_graph
        )


class _Env:
    def __init__(self, lookup=None):
        self._lookup = lookup or {}

    def get(self, key):
        return self._lookup.get(key)


def _ctx(env=None, agent_name="caller", creature_id="caller"):
    return ToolContext(
        agent_name=agent_name,
        session=None,
        working_dir=Path("."),
        creature_id=creature_id,
        environment=env,
    )


# ── resolve_group_context ──────────────────────────────────────


def _engine_with_graph(privileged=True):
    g = SimpleNamespace(graph_id="g1", creature_ids={"caller"}, channels=set())
    c = _Creature("caller", is_privileged=privileged)
    return _Engine({"caller": c}, graphs={"g1": g})


class TestResolveGroupContext:

    def test_caller_name_never_overrides_runtime_id(self):
        eng = _engine_with_graph()
        env = _Env({TERRARIUM_ENGINE_KEY: eng})
        ctx = _ctx(env=env, agent_name="caller", creature_id="ghost")
        with pytest.raises(gtc.GroupToolError, match="ghost"):
            gtc.resolve_group_context(ctx)

    def test_legacy_context_without_creature_id_is_explicitly_rejected(self):
        eng = _engine_with_graph()
        env = _Env({TERRARIUM_ENGINE_KEY: eng})
        ctx = SimpleNamespace(agent_name="caller", environment=env)
        with pytest.raises(gtc.GroupToolError, match="ToolContext.creature_id"):
            gtc.resolve_group_context(ctx)

    def test_require_privileged_rejects_non_privileged(self):
        eng = _engine_with_graph(privileged=False)
        env = _Env({TERRARIUM_ENGINE_KEY: eng})
        ctx = _ctx(env=env)
        with pytest.raises(gtc.GroupToolError, match="privileged"):
            gtc.resolve_group_context(ctx, require_privileged=True)

    def test_a_caller_without_a_live_graph_is_refused(self):
        orphan = _Engine({"caller": _Creature("caller", graph_id="gone")}, graphs={})
        for ctx, reason in (
            (None, "tool context"),
            (_ctx(env=None), "tool context"),
            (_ctx(env=_Env()), "live terrarium engine"),
            (_ctx(env=_Env({TERRARIUM_ENGINE_KEY: orphan})), "not assigned to a graph"),
        ):
            with pytest.raises(gtc.GroupToolError, match=reason):
                gtc.resolve_group_context(ctx)


# ── compute_group / resolve_group_target ──────────────────────


class TestResolveGroupTarget:
    @staticmethod
    def _context(*creatures):
        graph = SimpleNamespace(
            graph_id="g1", creature_ids={creature.creature_id for creature in creatures}
        )
        engine = _Engine(
            {creature.creature_id: creature for creature in creatures},
            graphs={"g1": graph},
        )
        return gtc.GroupContext(engine=engine, caller=creatures[0], graph=graph)

    def test_duplicate_display_name_is_ambiguous(self):
        a = _Creature("a", name="same")
        b = _Creature("b", name="same")
        with pytest.raises(gtc.GroupToolError, match="ambiguous"):
            gtc.resolve_group_target(self._context(a, b), "same")
