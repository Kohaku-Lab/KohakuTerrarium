"""Unit tests for :mod:`kohakuterrarium.core.agent.tools.plugin_options`."""

import types
from typing import Any

import pytest
import yaml

from kohakuterrarium.bootstrap.plugins import init_plugins
from kohakuterrarium.core.agent.history.selection import restore_plugin_selection
from kohakuterrarium.core.agent.notes.limits import LostLimits
from kohakuterrarium.core.agent.tools.plugin_options import (
    PLUGIN_OPTIONS_STATE_SUFFIX,
    PluginOptions,
)
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.packages.locations import packages_dir


class _Tide(BasePlugin):
    name = "tide"

    @classmethod
    def option_schema(cls):
        return {"height": {"type": "int", "min": 0, "max": 9}}


def _manager(*plugins):
    manager = PluginManager()
    for plugin in plugins:
        manager.register(plugin)
    return manager


class _FakeStore:
    def __init__(self):
        self.state: dict[str, Any] = {}


def _make_agent(*, manager=None, store=None, session=None, name="alice"):
    return types.SimpleNamespace(
        config=types.SimpleNamespace(name=name),
        plugins=manager,
        session_store=store,
        session=session,
        lost_limits={},
        config_notes=[],
    )


def test_what_is_set_is_told_and_an_unknown_plugin_refused():
    opts = PluginOptions(_make_agent(manager=_manager(_Tide())))
    assert opts.set("tide", {"height": 5}) == {"height": 5}
    assert opts.get("tide") == {"height": 5}
    with pytest.raises(KeyError):
        opts.set("ghost", {"k": "v"})


def test_a_saved_value_that_is_refused_now_stays_saved():
    """A session opened by a KT that takes less would lose what was set in it."""
    store = _FakeStore()
    key = f"alice:{PLUGIN_OPTIONS_STATE_SUFFIX}"
    store.state[key] = {"tide": {"height": 99}}
    opts = PluginOptions(_make_agent(manager=_manager(_Tide()), store=store))
    opts.apply()
    assert opts.list() == {}
    assert store.state[key] == {"tide": {"height": 99}}


def test_a_lost_limit_without_a_new_place_is_told_after_a_resume_too():
    folder = packages_dir() / "pots"
    folder.mkdir(parents=True)
    manifest = {"name": "pots", "plugins": [{"name": "jar", "gone": True}]}
    manifest["plugins"][0]["limits"] = {"flies": None}
    (folder / "kohaku.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    agent = _make_agent(manager=_manager(_Tide()), store=_FakeStore())
    agent.lost_limits = LostLimits(agent)
    agent.lost_limits.of_config([{"name": "jar", "options": {"flies": 3}}])
    agent.session_store.state["alice:plugin_selection"] = '["jar"]'
    restore_plugin_selection(agent)
    assert len(agent.config_notes) == 1 and "`flies: 3`" in agent.config_notes[0]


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
    now = restored_manager.get_plugin("budget").get_options()
    assert {name: value for name, value in now.items() if value is not None} == {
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


def test_options_of_a_plugin_that_is_not_there_wait_for_it():
    """Opening a session while a package is not installed lost what was set for it."""
    store = _FakeStore()
    key = f"alice:{PLUGIN_OPTIONS_STATE_SUFFIX}"
    first = {"walltime_budget": {"hard": 300}}
    store.state[key] = {"tide": {"height": 3}, "budget": first}
    without = PluginOptions(
        _make_agent(manager=init_plugins([{"name": "budget"}]), store=store)
    )
    without.apply()
    more = {"walltime_budget": {"hard": 400}}
    without.set("budget", more)
    assert without.list() == {"budget": more}
    manager = init_plugins([{"name": "budget"}])
    manager.register(_Tide())
    again = PluginOptions(_make_agent(manager=manager, store=store))
    again.apply()
    assert again.list() == {"tide": {"height": 3}, "budget": more}
