"""Unit tests for :mod:`kohakuterrarium.core.agent.tools.plugin_options`."""

import types
from typing import Any

import pytest

from kohakuterrarium.bootstrap.plugins import init_plugins
from kohakuterrarium.core.agent.tools.plugin_options import (
    PLUGIN_OPTIONS_STATE_SUFFIX,
    PluginOptions,
)


class _FakeManager:
    """Mimics PluginManager.set_plugin_options."""

    def __init__(self, registered=None):
        self._registered = set(registered) if registered is not None else {"budget"}
        self.calls: list[tuple] = []
        self.return_for: dict[str, dict] = {}
        self.raise_with: Exception | None = None

    def set_plugin_options(self, name, values):
        self.calls.append((name, dict(values)))
        if self.raise_with is not None:
            raise self.raise_with
        if name not in self._registered:
            raise KeyError(name)
        return dict(self.return_for.get(name, values))


class _FakeStore:
    def __init__(self):
        self.state: dict[str, Any] = {}


def _make_agent(*, manager=None, store=None, session=None, name="alice"):
    return types.SimpleNamespace(
        config=types.SimpleNamespace(name=name),
        plugins=manager,
        session_store=store,
        session=session,
    )


# ── set ──────────────────────────────────────────────────────────


class TestSet:

    def test_records_applied_values(self):
        mgr = _FakeManager(registered=["budget"])
        agent = _make_agent(manager=mgr)
        opts = PluginOptions(agent)
        out = opts.set("budget", {"max_turns": 5})
        assert out == {"max_turns": 5}
        assert opts.get("budget") == {"max_turns": 5}

    def test_empty_dict_clears(self):
        mgr = _FakeManager(registered=["budget"])
        mgr.return_for["budget"] = {}
        agent = _make_agent(manager=mgr)
        opts = PluginOptions(agent)
        opts._values["budget"] = {"k": "v"}
        out = opts.set("budget", {})
        assert out == {}
        assert opts.get("budget") == {}
        assert "budget" not in opts._values

    def test_unknown_plugin_propagates(self):
        mgr = _FakeManager(registered=["budget"])
        agent = _make_agent(manager=mgr)
        opts = PluginOptions(agent)
        with pytest.raises(KeyError):
            opts.set("ghost", {"k": "v"})


class TestPersistence:

    def test_session_store_written(self):
        mgr = _FakeManager()
        store = _FakeStore()
        agent = _make_agent(manager=mgr, store=store)
        opts = PluginOptions(agent)
        opts.set("budget", {"max_turns": 5})
        key = f"alice:{PLUGIN_OPTIONS_STATE_SUFFIX}"
        assert store.state[key]["budget"] == {"max_turns": 5}


# ── apply ────────────────────────────────────────────────────────


class TestApply:

    def test_loads_from_store_and_pushes_to_manager(self):
        mgr = _FakeManager(registered=["budget"])
        store = _FakeStore()
        store.state[f"alice:{PLUGIN_OPTIONS_STATE_SUFFIX}"] = {
            "budget": {"max_turns": 5}
        }
        agent = _make_agent(manager=mgr, store=store)
        opts = PluginOptions(agent)
        opts.apply()
        assert opts.get("budget") == {"max_turns": 5}
        # Push went through.
        assert ("budget", {"max_turns": 5}) in mgr.calls

    def test_loads_from_session_extra(self):
        mgr = _FakeManager(registered=["budget"])
        session = types.SimpleNamespace(
            extra={PLUGIN_OPTIONS_STATE_SUFFIX: {"budget": {"max_turns": 7}}}
        )
        agent = _make_agent(manager=mgr, session=session)
        opts = PluginOptions(agent)
        opts.apply()
        assert opts.get("budget") == {"max_turns": 7}

    def test_keyerror_during_apply_skipped(self):
        mgr = _FakeManager(registered=[])  # plugin not registered → KeyError
        store = _FakeStore()
        store.state[f"alice:{PLUGIN_OPTIONS_STATE_SUFFIX}"] = {
            "budget": {"max_turns": 5}
        }
        agent = _make_agent(manager=mgr, store=store)
        opts = PluginOptions(agent)
        opts.apply()
        # Entry silently dropped — no crash.
        assert opts.list() == {}

    def test_valueerror_during_apply_skipped(self):
        mgr = _FakeManager(registered=["budget"])
        mgr.raise_with = ValueError("bad option")
        store = _FakeStore()
        store.state[f"alice:{PLUGIN_OPTIONS_STATE_SUFFIX}"] = {
            "budget": {"max_turns": 99}
        }
        agent = _make_agent(manager=mgr, store=store)
        opts = PluginOptions(agent)
        opts.apply()
        assert opts.list() == {}

    def test_non_dict_entry_skipped(self):
        mgr = _FakeManager(registered=["budget"])
        store = _FakeStore()
        store.state[f"alice:{PLUGIN_OPTIONS_STATE_SUFFIX}"] = {"budget": "not a dict"}
        agent = _make_agent(manager=mgr, store=store)
        opts = PluginOptions(agent)
        opts.apply()
        assert mgr.calls == []


# ── _load_private_state store.state.get raises (lines 116-117) ──


def test_partial_runtime_overrides_preserve_constructor_options_across_resume():
    config = [
        {"name": "budget", "enabled": False, "options": {"turn_budget": [20, 40]}}
    ]
    store = _FakeStore()
    manager = init_plugins(config)
    options = PluginOptions(_make_agent(manager=manager, store=store))
    applied = options.set("budget", {"walltime_budget": {"hard": 300}})
    assert applied["turn_budget"] == [20, 40]
    assert options.get("budget") == {"walltime_budget": {"hard": 300}}
    options.set("budget", {"tool_call_budget": {"hard": 50}})
    restored_manager = init_plugins(config)
    restored = PluginOptions(_make_agent(manager=restored_manager, store=store))
    restored.apply()
    assert restored_manager.get_plugin("budget").get_options() == {
        "turn_budget": [20, 40],
        "walltime_budget": {"hard": 300},
        "tool_call_budget": {"hard": 50},
    }
    assert not restored_manager.is_enabled("budget")
    assert restored.get("budget") == {
        "walltime_budget": {"hard": 300},
        "tool_call_budget": {"hard": 50},
    }
    restored.set("budget", {"walltime_budget": {"hard": 400}})
    restored.apply()
    assert restored_manager.get_plugin("budget").get_options()["walltime_budget"] == {
        "hard": 400
    }
    assert restored.get("budget")["tool_call_budget"] == {"hard": 50}
