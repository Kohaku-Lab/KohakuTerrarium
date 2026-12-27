"""Unit tests for :mod:`kohakuterrarium.terrarium.creature.ops`.

Pure-function helpers — exercised against minimal stand-ins for
``Agent`` and ``Terrarium``.
"""

import asyncio
from types import SimpleNamespace

import pytest

import kohakuterrarium as kt
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.modules.tool.origin import ToolOrigin
from kohakuterrarium.session.readonly.live import LiveReadView
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.terrarium.creature import modules as cm
from kohakuterrarium.terrarium.creature import ops as co
from tests.helpers.loop_witness import LoopWitness

# ── agent_env ───────────────────────────────────


class TestEnvHelpers:
    def test_the_environment_is_shown_without_secrets(self, monkeypatch):
        monkeypatch.setenv("MY_API_KEY", "x")
        monkeypatch.setenv("KEEP_THIS", "y")
        out = co.agent_env(SimpleNamespace(executor=SimpleNamespace()))["env"]
        assert "KEEP_THIS" in out
        assert "MY_API_KEY" not in out


# ── module catalog ─────────────────────────────────────────────


class TestModuleCatalog:

    async def test_toggle_module_turns_a_tool_off_and_on(self, tmp_path):
        agent = await _tool_agent(tmp_path)
        out = await cm.agent_toggle_module(agent, "tool", "probe")
        assert out == {"name": "probe", "enabled": False, "warning": ""}
        assert agent.is_tool_enabled("probe") is False
        out = await cm.agent_toggle_module(agent, "tool", "probe")
        assert out["enabled"] is True and agent.is_tool_enabled("probe")

    async def test_toggle_module_native_tool_checks_the_kind(self, tmp_path):
        agent = await _tool_agent(tmp_path)
        with pytest.raises(KeyError):
            await cm.agent_toggle_module(agent, "native_tool", "probe")
        with pytest.raises(KeyError):
            await cm.agent_toggle_module(agent, "tool", "hosted")
        out = await cm.agent_toggle_module(agent, "native_tool", "hosted")
        assert out["enabled"] is False
        assert agent.disabled_tools == frozenset({"hosted"})

    async def test_list_modules_carries_tool_origin_and_state(
        self, tmp_path, monkeypatch
    ):
        agent = await _tool_agent(tmp_path)
        agent.set_tool_enabled("probe", False)
        rows = {(m["type"], m["name"]): m for m in cm.agent_list_modules(agent)}
        probe = rows[("tool", "probe")]
        assert probe["enabled"] is False
        assert probe["origin"] == {
            "kind": "mcp",
            "name": "lab",
            "label": "mcp:lab",
        }
        assert probe["schema"] == {} and probe["configured_options"] == {}
        hosted = rows[("native_tool", "hosted")]
        assert hosted["enabled"] is True
        assert hosted["origin"]["label"] == "runtime"
        (native,) = cm.agent_native_tool_inventory(agent)
        assert (native["name"], native["values"]) == ("hosted", {})
        assert native["option_schema"] == {}, "a schema that fails is an empty one"
        # One by one the same is told, and only of what there is.
        for kind, name in (("tool", "probe"), ("native_tool", "hosted")):
            told = cm.agent_get_module_options(agent, kind, name)
            assert told == {"type": kind, "name": name, "schema": {}, "options": {}}
            with pytest.raises(KeyError):
                cm.agent_get_module_options(agent, kind, "nobody")
        with pytest.raises(ValueError, match="Unknown module type"):
            cm.agent_get_module_options(agent, "hat", "probe")
        # What was set for it is shown with what can be set.
        size = {"size": {"type": "enum", "values": ["small", "big"]}}
        monkeypatch.setattr(
            _Probe, "provider_native_option_schema", staticmethod(lambda: size)
        )
        agent.native_tool_options.set("hosted", {"size": "big"})
        (native,) = cm.agent_native_tool_inventory(agent)
        assert native["values"] == {"size": "big"} and "size" in native["option_schema"]
        told = cm.agent_get_module_options(agent, "native_tool", "hosted")
        assert told["options"] == {"size": "big"}


class _Probe(BaseTool):
    def __init__(self, name, native=False):
        super().__init__()
        self._name = name
        self.is_provider_native = native

    @property
    def tool_name(self):
        return self._name

    @property
    def description(self):
        return self._name

    @property
    def execution_mode(self):
        return ExecutionMode.DIRECT

    @staticmethod
    def provider_native_option_schema():
        raise RuntimeError("schema build failed")

    async def _execute(self, args, **kwargs):
        return ToolResult(output="ran")


async def _tool_agent(tmp_path):
    cfg = AgentConfig(
        name="ops_agent",
        system_prompt="Test.",
        include_hints_in_prompt=False,
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
    )
    agent = await kt.Agent.build(cfg, llm=ScriptedLLM(["ok"]))
    agent.add_tool(_Probe("probe"), origin=ToolOrigin("mcp", "lab"))
    agent.add_tool(_Probe("hosted", native=True))
    return agent


# ── chat_history_for ───────────────────────────────────────────


class _Creature:
    def __init__(self, agent, graph_id="g1", name="alice"):
        self.agent = agent
        self.graph_id = graph_id
        self.name = name
        self.is_privileged = False
        self.parent_creature_id = None

    def get_status(self):
        return {
            "creature_id": "cid",
            "agent_id": "aid",
            "name": self.name,
            "is_running": True,
        }


class _Engine:
    def __init__(self, creatures=None, environments=None, graphs=None):
        self._creatures = creatures or {}
        self._environments = environments or {}
        self._graphs = graphs or {}
        self._session_stores = {}

    def get_creature(self, cid):
        if cid not in self._creatures:
            raise KeyError(cid)
        return self._creatures[cid]

    def get_graph(self, gid):
        if gid not in self._graphs:
            raise KeyError(gid)
        return self._graphs[gid]

    def list_graphs(self):
        return list(self._graphs.values())

    def list_output_wiring(self, cid):
        return []


class TestChatHistoryFor:

    async def test_branches_read_a_live_store_off_the_loop(self, tmp_path, monkeypatch):
        store = SessionStore(str(tmp_path / "s.kohakutr"))
        for branch in (1, 2):
            store.append_event(
                "alice",
                "user_message",
                {"content": "hi"},
                turn_index=1,
                branch_id=branch,
            )
        witness = LoopWitness(asyncio.get_running_loop())
        read, project = LiveReadView.get_resumable_events, co.project_branch_metadata

        def observed_read(*args, **kwargs):
            witness.observe()
            return read(*args, **kwargs)

        def observed_project(events):
            witness.observe()
            return project(events)

        monkeypatch.setattr(LiveReadView, "get_resumable_events", observed_read)
        monkeypatch.setattr(co, "project_branch_metadata", observed_project)
        agent = SimpleNamespace(session_store=None, model_calls={})
        eng = _Engine(creatures={"c1": _Creature(agent)})
        eng._session_stores["g1"] = store
        try:
            from_fallback = await co.chat_branches_for(eng, "c1")
            agent.session_store = store
            from_agent = await co.chat_branches_for(eng, "c1")
            store.close(update_status=False)
            after_close = await co.chat_branches_for(eng, "c1")
        finally:
            store.close(update_status=False)

        assert len(witness.results) == 5
        assert witness.never_blocked
        assert from_agent == from_fallback
        assert [row["turn_index"] for row in from_agent] == [1]
        assert [b["branch_id"] for b in from_agent[0]["branches"]] == [1, 2]
        assert from_agent[0]["latest"] == 2
        assert after_close == []


# ── build_runtime_graph_snapshot_for ──────────────────────────


class TestBuildRuntimeGraphSnapshot:

    @pytest.mark.parametrize(
        "path, name",
        [
            ("/s/night_ab12.kohakutr", "night_ab12"),
            ("/s/night_ab12.kohakutr.v2", "night_ab12"),
            ("/s/legacy_1.kt", "legacy_1"),
            ("/s/plain.db", "plain"),
            (f"/w/resume/{'0' * 32}-night_ab12.kohakutr", "night_ab12"),
            ("", ""),
        ],
    )
    def test_saved_session_name_is_the_store_file_stem(self, path, name):
        eng = _Engine()
        eng._session_stores["g1"] = SimpleNamespace(path=path)
        assert co.saved_session_name(eng, "g1") == name
        assert co.saved_session_name(eng, "missing") == ""
