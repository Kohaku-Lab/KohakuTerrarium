"""Mock-based unit tests for the per-creature delegate methods on
:class:`LocalTerrariumService`.

The existing ``test_service.py`` uses a real engine with a fake agent;
that fake doesn't implement the agent-level surfaces (scratchpad,
regenerate, edit_and_rerun, executor.get_running_jobs, etc.) that
service delegates exercise.  This file targets those delegates with a
mock-style agent so each branch flips.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


class _NamedPlugin(BasePlugin):
    """Minimal real ``BasePlugin`` — just a name — for registering into
    a real ``PluginManager`` so toggle delegates hit the genuine
    enable/disable surface instead of an invented ``set_plugin_enabled``.
    """

    def __init__(self, name: str) -> None:
        super().__init__()
        self.name = name


# ── helpers ───────────────────────────────────────────────────


class _MockAgent:
    def __init__(self):
        self.scratchpad = SimpleNamespace(to_dict=lambda: {"k": "v"})
        self.config = SimpleNamespace(model="m", name="c")
        self.trigger_manager = SimpleNamespace(list=lambda: [])
        self.registry = SimpleNamespace(list_tools=lambda: [], get_tool=lambda n: None)
        self.native_tool_options = SimpleNamespace(
            get=lambda n: {},
            list=lambda: {},
            set=lambda n, v: v,
        )
        self.plugins = None
        self.plugin_manager = None
        self.workspace = SimpleNamespace(get=lambda: "/wd", set=lambda p: p)
        self.executor = SimpleNamespace(
            get_running_jobs=lambda: [
                SimpleNamespace(job_id="j1", to_dict=lambda: {"id": "j1"})
            ],
            cancel=AsyncMock(return_value=True),
            _working_dir="/wd",
        )
        self.subagent_manager = SimpleNamespace(
            get_running_jobs=lambda: [],
            cancel=AsyncMock(return_value=False),
        )
        self.regenerate_last_response = AsyncMock()
        self.edit_and_rerun = AsyncMock(return_value=True)
        self.rewound: list[int] = []
        self.interrupt = MagicMock()
        self.interrupt_and_wait = AsyncMock(side_effect=self.interrupt)
        self.is_processing = False
        self._interrupt_direct_job = MagicMock(return_value=False)
        self._promote_handle = MagicMock(return_value=True)
        self.session = None
        self.session_store = None
        self.conversation_history = []
        self._processing_task = None
        self._direct_job_meta = {}
        self.input_module = None

    async def rewind_to(self, index):
        self.rewound.append(index)

    def get_system_prompt(self):
        return "you are X"

    def switch_model(self, model):
        self.config.model = model


class _MockCreature:
    def __init__(self):
        self.creature_id = "cid"
        self.name = "alice"
        self.graph_id = "g1"
        self.agent = _MockAgent()
        self.is_running = True
        self.is_privileged = False
        self.parent_creature_id = None
        self.listen_channels = []
        self.send_channels = []


def _build_service():
    engine = MagicMock()
    engine.wake_for_rerun = AsyncMock()
    engine.list_output_wiring = MagicMock(return_value=[])
    engine.wire_output = AsyncMock(return_value="edge-1")
    engine.unwire_output = AsyncMock(return_value=True)
    engine.unwire_output_sink = AsyncMock(return_value=True)
    engine.add_creature = AsyncMock()
    engine.remove_creature = AsyncMock()
    engine.start = AsyncMock()
    engine.stop = AsyncMock()
    engine.wake = AsyncMock(return_value=False)
    engine.shutdown = AsyncMock()
    engine.checkpoint_graph = AsyncMock(return_value=True)
    engine.add_channel = AsyncMock()
    engine.remove_channel = AsyncMock()
    engine.connect = AsyncMock()
    engine.disconnect = AsyncMock()
    engine.status = MagicMock(return_value={})
    engine.list_creatures = MagicMock(return_value=[])
    engine.list_graphs = MagicMock(return_value=[])
    engine._environments = {}
    engine._creatures = {}
    engine._session_stores = {}
    creature = _MockCreature()
    creature.inject_input = AsyncMock()

    def _chat_iter():
        async def gen():
            yield "x"

        return gen()

    creature.chat = MagicMock(return_value=_chat_iter())
    engine.get_creature = MagicMock(return_value=creature)
    return LocalTerrariumService(engine), creature


async def _real_service(*names, separate_graphs=False):
    """A service over a real engine hosting fake agents named ``names``."""
    builder = TestTerrariumBuilder()
    for name in names:
        builder = builder.with_creature(name)
    if separate_graphs:
        builder = builder.with_separate_graphs()
    engine = await builder.build()
    return LocalTerrariumService(engine), engine


# ── per-creature control (jobs / interrupt) ───────────────────


class TestJobs:
    async def test_interrupt(self):
        svc, engine = await _real_service("alice")
        try:
            agent = engine.get_creature("alice").agent
            agent.is_processing = True
            told = []
            agent.interrupt = lambda *, send_now=False, **_: told.append(send_now)
            await svc.interrupt("alice")
            await svc.interrupt("alice", send_now=True)
            assert told == [False, True]
        finally:
            await engine.shutdown()

    async def test_stop_job_via_subagent(self):
        svc, c = _build_service()
        c.agent._interrupt_direct_job.return_value = False
        c.agent.executor.cancel = AsyncMock(return_value=False)
        c.agent.subagent_manager.cancel = AsyncMock(return_value=True)
        out = await svc.stop_job("cid", "j1")
        assert out is True

    async def test_promote_job(self):
        svc, c = _build_service()
        out = await svc.promote_job("cid", "j1")
        assert out is True


# ── per-creature reads/writes via creature_ops ────────────────


class TestPerCreatureOps:

    async def test_edit_message_rejected_target_returns_false(self):
        # Edits that name a non-user message must surface as a plain
        # ``False`` so the route hands the client a 400. Returning the
        # dict shape here would mask the failure.
        svc, c = _build_service()
        c.agent.edit_and_rerun.return_value = False
        with pytest.raises(ValueError, match="cannot be edited"):
            await svc.edit_message("cid", 2, "new content")

    async def test_toggle_plugin_disables_a_real_plugin(self):
        """Regression guard for B-e2e-2: toggling ``enabled=False``
        actually disables the plugin on the creature's real
        ``PluginManager`` — observable via ``is_enabled``."""
        svc, c = _build_service()
        pm = PluginManager()
        pm.register(_NamedPlugin("p1"))
        c.agent.plugins = pm
        out = await svc.toggle_plugin("cid", "p1", False)
        assert out == {"plugin": "p1", "enabled": False}
        assert pm.is_enabled("p1") is False
        # And re-enabling flips it back on the same real manager.
        out = await svc.toggle_plugin("cid", "p1", True)
        assert out["enabled"] is True
        assert pm.is_enabled("p1") is True
