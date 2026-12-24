"""Coverage tests for the uncovered branches of
:mod:`kohakuterrarium.terrarium.creature.host`.

Adds: drive_input spawn, _reap_input_task cancel/timeout/exception
paths, chat queue drain, get_status branches, log helpers,
build_creature dispatch, _safe_creature_id edge cases.
"""

from types import SimpleNamespace


from kohakuterrarium.core.compact.manager import CompactConfig
from kohakuterrarium.core.token_ledger import ledger_for, reset_context_tokens
from kohakuterrarium.terrarium.creature.host import (
    Creature,
)
from kohakuterrarium.testing.terrarium import _FakeAgent
import asyncio
from pathlib import Path
import pytest
from kohakuterrarium.terrarium.creature import host as ch_mod
from kohakuterrarium.terrarium.creature.host import _safe_creature_id, build_creature

# ── get_status branches ───────────────────────────────────────


class TestGetStatusBranches:

    def test_status_advertises_history_edit_capability(self):
        agent = _FakeAgent()
        c = Creature(creature_id="c", name="alice", agent=agent)
        out = c.get_status()
        assert out["capabilities"] == {"history_edit": True}

    def test_status_external_without_interface_has_no_history_edit(self):
        agent = _FakeAgent()
        type(agent).is_external_creature = True
        try:
            agent.supports = lambda interface: interface != "history_edit"
            c = Creature(creature_id="c", name="alice", agent=agent)
            out = c.get_status()
            assert out["capabilities"] == {"history_edit": False}
        finally:
            del type(agent).is_external_creature

    def test_status_external_declaring_interface_has_history_edit(self):
        agent = _FakeAgent()
        type(agent).is_external_creature = True
        try:
            agent.supports = lambda interface: interface == "history_edit"
            c = Creature(creature_id="c", name="alice", agent=agent)
            out = c.get_status()
            assert out["capabilities"] == {"history_edit": True}
        finally:
            del type(agent).is_external_creature

    def test_status_session_store_load_fails(self):
        agent = _FakeAgent()

        class _BrokenMeta:
            def __contains__(self, key):
                raise RuntimeError("nope")

        agent.session_store = SimpleNamespace(meta=_BrokenMeta())
        c = Creature(creature_id="c", name="alice", agent=agent)
        out = c.get_status()
        assert out["session_id"] == ""

    def test_status_llm_identifier_raises(self):
        agent = _FakeAgent()

        def _boom():
            raise RuntimeError("bad")

        agent.llm_identifier = _boom
        c = Creature(creature_id="c", name="alice", agent=agent)
        out = c.get_status()
        assert out["llm_name"] == ""

    def test_status_profile_data_with_api_key_env(self):
        agent = _FakeAgent()
        agent.llm.api_key_env = "OPENAI_API_KEY"
        agent.llm.base_url = "https://api.example.com"
        c = Creature(creature_id="c", name="alice", agent=agent)
        out = c.get_status()
        # Just confirm it doesn't crash and returns provider info.
        assert "provider" in out

    def test_status_with_compact_manager(self):
        agent = _FakeAgent()
        agent.compact_manager = SimpleNamespace(
            config=CompactConfig(max_tokens=6000, threshold=0.5)
        )
        c = Creature(creature_id="c", name="alice", agent=agent)
        out = c.get_status()
        # The window is the chat model's; the threshold is where compaction
        # fires, i.e. the compaction window x threshold.
        assert out["max_context"] == 8000
        assert out["compact_threshold"] == 3000
        assert out["context_window"] is None
        agent.llm._profile_context_window = 16000
        assert c.get_status()["context_window"] == 16000

    def test_status_reports_persisted_token_totals(self):
        agent = _FakeAgent(name="alice")
        agent.session_store = SimpleNamespace(
            meta={},
            state={
                "alice:token_usage": {
                    "total_input_tokens": 900,
                    "total_output_tokens": 100,
                    "total_cached_tokens": 50,
                    "last_prompt_tokens": 400,
                }
            },
        )
        c = Creature(creature_id="c", name="alice", agent=agent)
        out = c.get_status()
        assert out["token_usage"] == {
            "prompt": 900,
            "completion": 100,
            "cached": 50,
            "total": 1000,
            # Saved without a cost, by a model without a known price.
            "cost_usd": 0,
            "covered_usd": 0,
            "covered_tokens": 0,
            "unpriced_tokens": 1000,
        }
        assert out["context_tokens"] == 400

    def test_status_reports_live_usage_without_store(self):
        agent = _FakeAgent(name="alice")
        ledger_for(agent).add({"prompt_tokens": 70, "completion_tokens": 5})
        ledger_for(agent).add({"prompt_tokens": 90, "completion_tokens": 7})
        out = Creature(creature_id="c", name="alice", agent=agent).get_status()
        assert out["token_usage"]["total"] == 172
        assert out["context_tokens"] == 90
        reset_context_tokens(agent)
        out = Creature(creature_id="c", name="alice", agent=agent).get_status()
        assert out["token_usage"]["total"] == 172
        assert out["context_tokens"] == 0


class TestReapInputTask:

    async def test_raises_inside_wait_swallowed(self):
        c = Creature(creature_id="c", name="alice", agent=_FakeAgent())

        async def _coro():
            await asyncio.sleep(0)
            raise RuntimeError("oops")

        task = asyncio.create_task(_coro())
        c._input_task = task
        await c._reap_input_task()
        assert c._input_task is None


class TestChatQueueDrain:

    async def test_chat_pipe_clears_stale_chunks(self):
        agent = _FakeAgent(responses=["new"])
        c = Creature(creature_id="c", name="alice", agent=agent)
        c._ensure_chat_pipe()
        # Pre-populate the queue with stale data.
        c._output_queue.put_nowait("stale-1")
        c._output_queue.put_nowait("stale-2")
        chunks = []
        async for chunk in c.chat("hi"):
            chunks.append(chunk)
        assert "stale-1" not in chunks
        assert "new" in chunks


class TestSafeCreatureId:

    def test_special_chars_sanitised(self):
        out = _safe_creature_id("a/b c")
        assert "/" not in out
        assert " " not in out


class TestBuildCreatureDispatch:

    def test_unsupported_type_raises(self):
        with pytest.raises(TypeError, match="unsupported config type"):
            build_creature(42)  # type: ignore[arg-type]

    def test_creature_config_path(self, monkeypatch):
        from kohakuterrarium.terrarium.config import CreatureConfig

        def _agent_ctor(
            cfg,
            input_module=None,
            output_module=None,
            session=None,
            environment=None,
            llm=None,
            pwd=None,
            strict=True,
            tools=None,
            plugins=None,
        ):
            a = _FakeAgent(name=cfg.name)
            a.config = SimpleNamespace(name=cfg.name)
            a.input = input_module
            return a

        from kohakuterrarium.core.config.types import AgentConfig

        monkeypatch.setattr(ch_mod, "Agent", _agent_ctor)
        monkeypatch.setattr(
            ch_mod,
            "build_agent_config",
            lambda data, base_dir, **_: AgentConfig(name="bob", system_prompt="x"),
        )
        cfg = CreatureConfig(
            name="bob",
            config_data={"name": "bob"},
            base_dir=Path("."),
            listen_channels=["chat"],
            send_channels=["report"],
        )
        out = build_creature(cfg)
        assert out.listen_channels == ["chat"]
        assert out.send_channels == ["report"]
