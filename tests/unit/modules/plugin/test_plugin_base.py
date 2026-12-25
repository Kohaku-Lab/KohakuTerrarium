"""What a plugin gets from its context, whose state it keeps and where it applies."""

import types
from contextlib import closing

import pytest

from kohakuterrarium.core.conversation.pinned import PinnedContext
from kohakuterrarium.core.conversation.pinned import state_key as pinned_state_key
from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginContext,
    ToolVisibility,
)
from kohakuterrarium.modules.plugin.option_validation import PluginOptionError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.utils.project_key import project_key


def _context(host=None, plugin="p", agent="a", **more):
    return PluginContext(
        agent_name=agent, _host_agent=host, _plugin_name=plugin, **more
    )


def _host(**attributes):
    return types.SimpleNamespace(**attributes)


class TestContext:
    async def test_a_plugin_without_an_agent_does_nothing_instead_of_failing(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
        context = _context(agent="solo", plugin="journal", working_dir=tmp_path)
        assert context.switch_model("gpt-5") == ""
        context.inject_event(object())
        context.inject_message_before_llm("user", "hi")
        assert context.pin_message("persona", "user", "hi") is False
        assert context.unpin_message("persona") is False
        context.set_state("key", "value")
        assert context.get_state("key") is None
        assert await context.conversation() == []
        assert context.background_model() is None
        context.record_usage("journal", {"prompt_tokens": 3})
        assert context.data_dir() == tmp_path / "config" / "plugins" / "journal"
        info = context.creature
        assert (info.name, info.config_ref) == ("solo", "solo")
        assert info.working_dir == tmp_path
        assert info.project_key == project_key(tmp_path)
        for unattached in (context, _context(_host())):
            assert unattached.widgets is None
            await unattached.emit(object())
            with pytest.raises(RuntimeError):
                await unattached.emit_and_wait(object())

    def test_an_event_goes_to_the_queue_of_the_agent_before_its_controller(self):
        posted, pushed = [], []
        controller = _host(push_event_sync=pushed.append)
        _context(_host(controller=controller, post_event=posted.append)).inject_event(1)
        assert (posted, pushed) == ([1], [])
        _context(_host(controller=controller)).inject_event(2)
        assert (posted, pushed) == ([1], [2])

    def test_a_pinned_message_is_in_the_context_and_in_the_session(self):
        store = _host(state={})
        controller = _host(pinned=PinnedContext())
        context = _context(
            _host(controller=controller, session_store=store, config=_host(name="a"))
        )
        assert context.pin_message("persona", "user", "look") is True
        assert [key for key, _ in controller.pinned.pinned()] == ["persona"]
        assert store.state[pinned_state_key("a")][0]["key"] == "persona"
        assert context.unpin_message("persona") is True
        assert len(controller.pinned) == 0 and store.state[pinned_state_key("a")] == []


class TestState:
    def test_state_belongs_to_one_plugin_of_one_creature_and_is_kept(self, tmp_path):
        path = tmp_path / "plugins.kohakutr"
        host = _host()
        owners = [
            _context(host, agent=agent, plugin=plugin)
            for agent, plugin in (
                ("a", "budget"),
                ("b", "budget"),
                ("a", "permgate"),
                ("a:b", "c"),
                ("a", "b:c"),
            )
        ]
        with closing(SessionStore(path)) as store:
            host.session_store = store
            for number, owner in enumerate(owners):
                assert owner.get_state("turns") is None
                owner.set_state("turns", number)
        with closing(SessionStore(path)) as reopened:
            host.session_store = reopened
            assert [owner.get_state("turns") for owner in owners] == [0, 1, 2, 3, 4]

    def test_state_of_an_old_session_is_read_until_the_creature_writes_its_own(
        self, tmp_path
    ):
        with closing(SessionStore(tmp_path / "legacy.kohakutr")) as store:
            store.state["plugin:budget:turns"] = 7
            host = _host(session_store=store)
            a, b, unnamed = (
                _context(host, agent=agent, plugin="budget") for agent in ("a", "b", "")
            )
            assert a.get_state("turns") == b.get_state("turns") == 7
            a.set_state("turns", None)
            assert (a.get_state("turns"), b.get_state("turns")) == (None, 7)
            b.set_state("turns", 9)
            assert a.get_state("turns") is None
            assert store.state["plugin:budget:turns"] == 7
            assert unnamed.get_state("turns") == 7
            unnamed.set_state("turns", 11)
            assert store.state["plugin:budget:turns"] == 11
            assert b.get_state("turns") == 9


@pytest.mark.parametrize(
    "applies_to, agent, model, applies",
    [
        ({}, "anything", "", True),
        ({"agent_names": ["swe", "ops"]}, "swe", "", True),
        ({"agent_names": ["swe", "ops"]}, "other", "", False),
        ({"model_patterns": ["^codex/", "opus"]}, "a", "codex/x", True),
        ({"model_patterns": ["^codex/", "opus"]}, "a", "claude-opus-4", True),
        ({"model_patterns": ["^codex/", "opus"]}, "a", "gpt-4", False),
        # a pattern that is no regular expression restricts nothing
        ({"model_patterns": ["(unclosed"]}, "a", "x", True),
    ],
)
def test_where_a_plugin_applies(applies_to, agent, model, applies):
    plugin = type("Scoped", (BasePlugin,), {"applies_to": applies_to})()
    context = PluginContext(agent_name=agent, model=model)
    assert plugin.should_apply(context) is applies


class TestOptions:
    def test_a_refused_option_changes_nothing_and_an_accepted_one_takes_effect(self):
        class Configurable(BasePlugin):
            def __init__(self):
                super().__init__()
                self.options = {"limit": 10}
                self.derived = None

            @classmethod
            def option_schema(cls):
                return {"limit": {"type": "int", "min": 1, "max": 100, "default": 5}}

            def refresh_options(self):
                self.derived = self.options["limit"] * 2

        plugin = Configurable()
        plugin.get_options()["limit"] = 999
        with pytest.raises(PluginOptionError):
            plugin.set_options({"limit": 999})
        assert plugin.get_options() == {"limit": 10} and plugin.derived is None
        assert plugin.set_options({"limit": 20}) == {"limit": 20}
        assert plugin.derived == 40
        # an emptied one is at its default again
        assert plugin.set_options({"limit": None}) == {"limit": 5}

    def test_a_plugin_that_never_called_its_base_has_no_options(self):
        class NoSuperInit(BasePlugin):
            def __init__(self):
                self.set_up = True

        assert NoSuperInit().get_options() == NoSuperInit().set_options({}) == {}


@pytest.mark.parametrize(
    "visibility, seen, unrestricted",
    [
        ({}, ["read", "bash", "grep"], True),
        ({"allowed_tools": {"read"}}, ["read"], False),
        ({"allowed_tools": set()}, [], False),
        ({"allowed_subagents": set()}, ["read", "bash", "grep"], False),
        ({"hidden_tools": {"bash"}}, ["read", "grep"], False),
        (
            {"allowed_tools": {"read", "bash"}, "hidden_tools": {"bash"}},
            ["read"],
            False,
        ),
    ],
)
def test_which_tools_a_visibility_allows(visibility, seen, unrestricted):
    shown = ToolVisibility(**{key: frozenset(v) for key, v in visibility.items()})
    assert [n for n in ("read", "bash", "grep") if shown.allows_tool(n)] == seen
    assert shown.is_unrestricted() is unrestricted
