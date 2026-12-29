"""Unit tests for :mod:`kohakuterrarium.core.agent.history.selection`."""

import json
from contextlib import closing

import pytest

from kohakuterrarium import Agent
from kohakuterrarium.core.agent.history.selection import (
    load_plugin_selection,
    persist_plugin_selection,
    restore_selections,
)
from kohakuterrarium.core.config.settings import keep_settings, saved_settings
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM


class _Store:
    def __init__(self):
        self.state = {}


class _Config:
    def __init__(self, name="alice"):
        self.name = name


class _Plugin:
    def __init__(self, name):
        self.name = name


class _PluginManager:
    def __init__(self, plugins, by_default=()):
        self._by_default = set(by_default)
        self._plugins = [p if isinstance(p, _Plugin) else _Plugin(p) for p in plugins]
        self._disabled = set()

    def get_plugin(self, name):
        return next((p for p in self._plugins if p.name == name), None)

    def is_enabled(self, name):
        return name not in self._disabled

    def enable(self, name, *, by_hand=True):
        self._disabled.discard(name)
        self._by_default.discard(name)

    def default_on_names(self):
        return self._by_default - self._disabled

    def disable(self, name, *, by_hand=True):
        self._disabled.add(name)

    def list_plugins(self):
        return [
            {"name": p.name, "enabled": p.name not in self._disabled}
            for p in self._plugins
        ]


class _Agent:
    def __init__(self, name="alice", store=None, plugins=None):
        self.config = _Config(name)
        self.session_store = store or _Store()
        self.plugins = plugins
        self.switched = []
        self.restored_tools = []

    def restore_disabled_tools(self, names):
        self.restored_tools.append(list(names))

    def switch_model(self, selector):
        if selector == "bad/model":
            raise ValueError("unknown profile")
        self.switched.append(selector)
        return selector


class TestLoad:

    @pytest.mark.parametrize(
        "saved, names, ok",
        [
            ("{not json", [], False),
            # Blank is corruption, not "the user turned all off".
            (None, [], False),
            ("", [], False),
            ("absent", [], False),
            ("[]", [], True),
            ('["budget", 42]', ["budget"], True),
        ],
    )
    def test_a_saved_plugin_selection_is_read(self, saved, names, ok):
        store = _Store()
        if saved != "absent":
            store.state["alice:plugin_selection"] = saved
        assert load_plugin_selection(_Agent(store=store)) == (names, ok)


class TestRestore:
    def test_restore_ignores_invalid_model(self):
        store = _Store()
        store.state["alice:model_selection"] = "bad/model"
        agent = _Agent(store=store)
        restore_selections(agent)
        assert agent.switched == []

    @pytest.mark.parametrize(
        "saved, on",
        [
            # What was never saved, or cannot be read, leaves the config as it is.
            (None, ["other"]),
            ("{not json", ["other"]),
            ("[]", []),
            # On and off as saved; a plugin that is gone is passed over.
            ('["budget", "gone"]', ["budget"]),
        ],
    )
    def test_plugins_are_on_and_off_as_saved(self, saved, on):
        store = _Store()
        if saved is not None:
            store.state["alice:plugin_selection"] = saved
        plugins = _PluginManager(["budget", "other"])
        plugins.disable("budget")
        restore_selections(_Agent(store=store, plugins=plugins))
        assert [n for n in ("budget", "other") if plugins.is_enabled(n)] == on

    def test_a_plugin_that_came_later_is_not_taken_for_turned_off(self):
        store = _Store()
        saved = _Agent(store=store, plugins=_PluginManager(["budget", "other"]))
        saved.plugins.disable("other")
        persist_plugin_selection(saved, ["budget"])
        agent = _Agent(store=store, plugins=_PluginManager(["budget", "other", "new"]))
        restore_selections(agent)
        assert not agent.plugins.is_enabled("other")
        assert agent.plugins.is_enabled("new")

    def test_a_selection_of_kt_2_does_not_turn_off_what_kt_3_brought(self):
        store = _Store()
        store.state["alice:plugin_selection"] = json.dumps(["ui.apps"])
        names = ["ui.apps", "repeat_guard", "persistent", "computer"]
        agent = _Agent(store=store, plugins=_PluginManager(names))
        restore_selections(agent)
        on = [name for name in names if agent.plugins.is_enabled(name)]
        assert on == ["ui.apps", "persistent", "computer"]

    @pytest.mark.parametrize(
        "known, on, chosen",
        [
            (None, ["browser"], True),
            (None, [], False),
            (["browser"], ["browser"], True),
            (["browser"], [], False),
        ],
    )
    def test_the_browser_of_an_older_session(self, known, on, chosen):
        """It was off until somebody turned it on, and is on by default today."""
        store = _Store()
        store.state["alice:plugin_selection"] = json.dumps(on)
        if known is not None:
            store.state["alice:plugins_known"] = json.dumps(known)
        plugins = _PluginManager(["browser"], by_default=["browser"])
        restore_selections(_Agent(store=store, plugins=plugins))
        assert plugins.is_enabled("browser")
        assert ("browser" not in plugins.default_on_names()) is chosen

    def test_what_became_a_default_comes_on_once_and_stays_off_when_turned_off(self):
        """An earlier KT 3 knew ``ui.view``, off by default, and did not say so."""
        store = _Store()
        names = ["ui.apps", "ui.view"]
        store.state["alice:plugin_selection"] = json.dumps(["ui.apps"])
        store.state["alice:plugins_known"] = json.dumps(names)
        agent = _Agent(store=store, plugins=_PluginManager(names))
        restore_selections(agent)
        assert agent.plugins.is_enabled("ui.view")

        agent.plugins.disable("ui.view")
        persist_plugin_selection(agent, ["ui.apps"])
        again = _Agent(store=store, plugins=_PluginManager(names))
        restore_selections(again)
        assert not again.plugins.is_enabled("ui.view")


def test_a_copy_of_the_session_has_all_of_the_choice(tmp_path):
    """What nobody chose is on by default there too, not a choice of the user."""
    names = ["browser", "budget", "ui.apps"]
    with (
        closing(SessionStore(tmp_path / "one.kohakutr")) as store,
        closing(SessionStore(tmp_path / "copy.kohakutr")) as copy,
    ):
        store.meta["agents"] = ["alice"]
        plugins = _PluginManager(names, by_default=["browser"])
        persist_plugin_selection(_Agent(store=store, plugins=plugins), ["browser"])
        keep_settings(copy, saved_settings(store))
        assert dict(copy.state.items()) == dict(store.state.items())
        restored = _PluginManager(names, by_default=["browser"])
        restore_selections(_Agent(store=copy, plugins=restored))
        assert restored.is_enabled("browser") and not restored.is_enabled("budget")
        assert "browser" in restored.default_on_names()


class TestRuntimeToggleIsPersisted:
    async def test_enabling_a_plugin_outside_the_toggle_api_survives_resume(
        self, tmp_path
    ):
        config = tmp_path / "config.yaml"
        config.write_text(
            "name: picker\nsystem_prompt: offline\ninput: {type: none}\n"
            "output: {type: stdout}\n"
        )
        agent = await Agent.build(
            str(config), llm=ScriptedLLM(["OK"]), io="headless", pwd=tmp_path
        )
        store = SessionStore(str(tmp_path / "s.kohakutr"))
        try:
            agent.attach_session_store(store)
            name = next(
                p["name"] for p in agent.plugins.list_plugins() if not p["enabled"]
            )

            agent.plugins.enable(name)
            enabled, ok = load_plugin_selection(agent, store)
            assert ok and name in enabled

            agent.plugins.disable(name)
            enabled, ok = load_plugin_selection(agent, store)
            assert ok and name not in enabled
        finally:
            store.close(update_status=False)
