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

# ── get_status branches ───────────────────────────────────────


class TestGetStatusBranches:

    def test_status_advertises_history_edit_capability(self):
        agent = _FakeAgent()
        c = Creature(creature_id="c", name="alice", agent=agent)
        out = c.get_status()
        assert out["capabilities"] == {"history_edit": True, "become_two": True}

    def test_status_external_without_interface_has_no_history_edit(self):
        agent = _FakeAgent()
        type(agent).is_external_creature = True
        try:
            agent.supports = lambda interface: interface != "history_edit"
            c = Creature(creature_id="c", name="alice", agent=agent)
            out = c.get_status()
            assert out["capabilities"] == {"history_edit": False, "become_two": False}
        finally:
            del type(agent).is_external_creature

    def test_status_external_declaring_interface_has_history_edit(self):
        agent = _FakeAgent()
        type(agent).is_external_creature = True
        try:
            agent.supports = lambda interface: interface == "history_edit"
            c = Creature(creature_id="c", name="alice", agent=agent)
            out = c.get_status()
            assert out["capabilities"] == {"history_edit": True, "become_two": False}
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
            "pictures": 0,
            "videos": 0,
            "covered_media": 0,
            "unpriced_media": 0,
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
