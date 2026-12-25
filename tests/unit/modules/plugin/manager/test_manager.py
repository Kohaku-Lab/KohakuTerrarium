"""The order of hooks, what a broken plugin may not break, and what a switch rolls back."""

import asyncio
import gc
import warnings
from types import SimpleNamespace

import pytest

from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginBlockError,
    PluginContext,
    PluginLockedError,
    ToolVisibility,
)
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.user_command.aggregate import UserCommandCollisionError


def _plugin(plugin_name, plugin_priority=50, **members):
    """A plugin with the given methods; a value that is no function is what the method answers."""

    def method(value):
        return value if callable(value) else lambda self, *a, **k: value

    body = {
        key: value if key == "applies_to" else method(value)
        for key, value in members.items()
    }
    plugin = type("Plugin", (BasePlugin,), body)()
    plugin.name, plugin.priority = plugin_name, plugin_priority
    return plugin


def _manager(*plugins):
    manager = PluginManager()
    for plugin in plugins:
        manager.register(plugin)
    return manager


def _broken(self, *args, **kwargs):
    raise RuntimeError("plugin bug")


def _adding(tag):
    async def pre_llm_call(self, messages, **kwargs):
        return messages + [tag]

    return pre_llm_call


async def _load(manager, **context):
    await manager.load_all(PluginContext(**{"agent_name": "a", **context}))
    return manager


def _names(*names):
    return frozenset(names)


class TestHooks:
    async def test_hooks_run_by_priority_and_each_sees_the_one_before(self):
        def suffix(text):
            async def post_llm_call(self, response, messages=None, **kwargs):
                return f"{response}{text}{messages}"

            return post_llm_call

        off = _plugin("off", pre_llm_call=_adding("OFF"))
        manager = _manager(
            _plugin("late", 90, pre_llm_call=_adding("B"), post_llm_call=suffix("-2")),
            _plugin("early", 10, pre_llm_call=_adding("A"), post_llm_call=suffix("-1")),
            _plugin("no hook at all"),
            _plugin("broken", 50, pre_llm_call=_broken, post_llm_call=_broken),
            off,
        )
        manager.disable("off")

        async def original(messages):
            return "".join(messages)

        call = manager.wrap_method(
            "pre_llm_call", "post_llm_call", original, input_kwarg="messages"
        )
        given = "['A', 'B']"
        assert await call([]) == f"AB-1{given}-2{given}"
        assert await manager.run_pre_hooks("pre_llm_call", []) == ["A", "B"]

    async def test_only_a_block_of_a_plugin_stops_the_call(self):
        async def block(self, args, **kwargs):
            raise PluginBlockError("blocked by policy")

        ran, timed = [], []

        async def original(args):
            ran.append(args)

        manager = _manager(_plugin("guard", pre_tool_execute=block))
        manager.set_hook_timing_callback(lambda h, n, ms, b: timed.append((h, n, b)))
        call = manager.wrap_method("pre_tool_execute", "post_tool_execute", original)
        with pytest.raises(PluginBlockError, match="blocked by policy"):
            await call({})
        with pytest.raises(PluginBlockError):
            await manager.run_pre_hooks("pre_tool_execute", {})
        assert ran == [] and timed == [("pre_tool_execute", "guard", True)] * 2

    async def test_a_plugin_whose_condition_is_broken_still_applies(self):
        manager = await _load(
            _manager(
                _plugin("p", should_apply=_broken, pre_llm_call=_adding("RAN")),
            )
        )
        assert await manager.run_pre_hooks("pre_llm_call", []) == ["RAN"]

    async def test_notices_reach_every_plugin_that_wants_them(self):
        seen, timed = [], []

        def sync(self, **kwargs):
            seen.append(kwargs)

        class Duck:
            name, priority = "duck", 50

            async def on_turn_end(self, event, interrupted):
                seen.append("duck")

        manager = _manager(
            _plugin("idle"),
            _plugin("broken", 10, on_turn_end=_broken),
            _plugin("sync", on_turn_end=sync),
            _plugin("off", on_turn_end=sync),
            Duck(),
        )
        manager.disable("off")
        manager.set_hook_timing_callback(lambda h, n, ms, b: timed.append(n))
        await manager.notify("on_turn_end", event="e", interrupted=True)
        assert seen == [{"event": "e", "interrupted": True}, "duck"]
        assert "idle" not in timed

    @pytest.mark.parametrize(
        "votes, proceeds",
        [((), True), ((None, True), True), ((None, False), False), ((_broken,), True)],
    )
    async def test_one_no_is_a_veto_and_a_broken_vote_is_none(self, votes, proceeds):
        manager = _manager(
            _plugin("no vote"),
            *(_plugin(f"p{i}", on_compact_start=v) for i, v in enumerate(votes)),
        )
        asked = manager.should_proceed("on_compact_start", context_length=1)
        assert await asked is proceeds


class TestCollectors:
    async def test_a_broken_plugin_and_one_that_is_off_add_nothing(self):
        def told(name, priority=50, value=None):
            return _plugin(
                name,
                priority,
                get_prompt_content=value and value.upper(),
                contribute_commands=value and {value: "command"},
                contribute_user_commands=value and {value: SimpleNamespace()},
                contribute_termination_check=lambda self: value and value.upper,
                runtime_services=value and {value: 1},
                contribute_tools=value and [value],
            )

        broken = _plugin(
            "broken",
            1,
            get_prompt_content=_broken,
            contribute_commands=_broken,
            contribute_user_commands=_broken,
            contribute_termination_check=_broken,
            runtime_services=_broken,
            contribute_tools=_broken,
        )
        off = told("off", value="off")
        manager = _manager(
            told("late", 90, "b"), told("early", 10, "a"), told("empty"), broken, off
        )
        manager.disable("off")
        await _load(manager)
        assert manager.collect_prompt_contributions(PluginContext()) == ["A", "B"]
        assert {
            name: command
            for _, commands in manager.collect_commands()
            for name, command in commands.items()
        } == {"a": "command", "b": "command"}
        checkers = manager.collect_termination_checkers()
        assert [(name, check()) for name, check in checkers] == [
            ("early", "A"),
            ("late", "B"),
        ]
        assert manager.collect_runtime_services(None) == {"a": 1, "b": 1}
        assert manager.collect_contributed_tools() == [("early", "a"), ("late", "b")]
        commands = manager.collect_user_commands()
        assert [(c.name, c.provenance.origin) for c in commands] == [
            ("a", "early"),
            ("b", "late"),
        ]

    @pytest.mark.parametrize(
        "answers, seen",
        [
            ([], None),
            ([None], None),
            # a wrong type or an error restricts nothing
            ([_names("read"), _broken], None),
            # both must allow; None never widens
            (
                [
                    ToolVisibility(allowed_tools=_names("read", "bash")),
                    None,
                    ToolVisibility(
                        allowed_tools=_names("bash", "edit"),
                        allowed_subagents=_names("worker"),
                    ),
                ],
                ToolVisibility(
                    allowed_tools=_names("bash"), allowed_subagents=_names("worker")
                ),
            ),
            (
                [ToolVisibility(allowed_subagents=_names())],
                ToolVisibility(allowed_subagents=_names()),
            ),
        ],
    )
    def test_the_tools_a_creature_sees_are_those_every_plugin_allows(
        self, answers, seen
    ):
        off = _plugin("off", get_tool_visibility=ToolVisibility(allowed_tools=_names()))
        manager = _manager(
            off,
            *(_plugin(f"p{i}", get_tool_visibility=a) for i, a in enumerate(answers)),
        )
        manager.disable("off")
        assert manager.collect_tool_visibility() == seen

    async def test_visibility_follows_the_model_of_now_and_the_plugins_state(self):
        only_read = ToolVisibility(allowed_tools=_names("read"))
        host = SimpleNamespace(
            llm=SimpleNamespace(model="fast/x"),
            session_store=SimpleNamespace(state={}),
        )

        def unless_promoted(self, context):
            return None if context.get_state("promoted") else only_read

        slow = _plugin(
            "slow",
            applies_to={"model_patterns": ["^slow/"]},
            get_tool_visibility=unless_promoted,
        )
        manager = await _load(_manager(slow), model="fast/x", _host_agent=host)
        assert manager.collect_tool_visibility() is None
        host.llm.model = "slow/x"
        assert manager.collect_tool_visibility() == only_read
        context = PluginContext(agent_name="a", _host_agent=host, _plugin_name="slow")
        context.set_state("promoted", True)
        assert manager.collect_tool_visibility() is None

    def test_a_plugin_is_asked_for_its_tools_once_until_it_is_replaced(self):
        asked = []

        def tools(name):
            def contribute_tools(self):
                asked.append(name)
                return [name]

            return _plugin("apps", contribute_tools=contribute_tools)

        manager = _manager(tools("first"))
        assert manager.collect_contributed_tools() == [("apps", "first")]
        manager.disable("apps")
        assert manager.collect_contributed_tools() == []
        manager.enable("apps")
        assert manager.collect_contributed_tools() == [("apps", "first")]
        manager.unregister("apps")
        assert manager.collect_contributed_tools() == []
        manager.register(tools("second"))
        assert manager.collect_contributed_tools() == [("apps", "second")]
        assert asked == ["first", "second"]


class TestLoading:
    async def test_a_plugin_turned_on_later_is_loaded_then_and_only_it(self):
        loaded = []

        async def on_load(self, context):
            loaded.append((self.name, context.agent_name))
            if self.name == "b":
                raise RuntimeError("load failed")

        manager = await _load(
            _manager(_plugin("a", on_load=on_load), _plugin("b", on_load=on_load))
        )
        assert loaded == [("a", "a"), ("b", "a")]
        manager.disable("b")
        manager.enable("b")
        await manager.load_pending()
        await manager.load_pending()
        assert loaded == [("a", "a"), ("b", "a"), ("b", "a")]

    async def test_unloading_goes_backwards_and_past_a_plugin_that_fails(self):
        order = []

        async def on_unload(self):
            order.append(self.name)
            if self.name == "middle":
                raise RuntimeError("unload failed")

        manager = _manager(
            *(
                _plugin(name, priority, on_unload=on_unload)
                for priority, name in enumerate(("first", "middle", "last"))
            )
        )
        await _load(manager)
        await manager.unload_all()
        assert order == ["last", "middle", "first"]

    @pytest.mark.parametrize("error", [OSError, asyncio.CancelledError])
    async def test_strict_unload_retries_only_what_failed_until_the_next_load(
        self, error
    ):
        released, held = [], {"broken"}

        async def on_unload(self):
            if self.name in held:
                raise error("resource still held")
            released.append(self.name)

        good = _plugin("good", on_unload=on_unload)
        manager = _manager(good, _plugin("broken", on_unload=on_unload))
        await _load(manager)
        with pytest.raises(error, match="still held"):
            await manager.unload_all(strict=True)
        assert released == ["good"]
        held.clear()
        await manager.unload_all(strict=True)
        await manager.unload_all(strict=True)
        assert released == ["good", "broken"]
        await _load(manager)
        await manager.unload_all(strict=True)
        assert released[2:] == ["broken", "good"]


class _Host:
    """An agent whose commands and prompt are made anew after a switch."""

    def __init__(self, broken=""):
        self.manager, self.broken, self.calls, self.commands = None, broken, [], set()

    def refresh_user_commands(self):
        self.calls.append("commands")
        self.commands = {c.name for c in self.manager.collect_user_commands()}
        if self.broken == "commands":
            raise UserCommandCollisionError("two commands of one name")

    def refresh_system_prompt(self):
        self.calls.append("prompt")
        if self.broken == "prompt":
            raise RuntimeError("prompt build failed")


class TestSwitching:
    @pytest.mark.parametrize("broken", ["", "commands", "prompt"])
    @pytest.mark.parametrize("on_before", [True, False])
    async def test_a_switch_that_cannot_refresh_the_agent_is_taken_back(
        self, on_before, broken
    ):
        cleaned = []
        plugin = _plugin(
            "goal",
            contribute_user_commands={"goal": SimpleNamespace()},
            on_disable=lambda self: cleaned.append(manager.is_enabled("goal")),
        )
        manager = _manager(plugin)
        if not on_before:
            manager.disable("goal")
            cleaned.clear()
        host = _Host(broken)
        host.manager = manager
        await _load(manager, _host_agent=host)
        switch = manager.disable if on_before else manager.enable
        if broken:
            with pytest.raises((UserCommandCollisionError, RuntimeError)):
                switch("goal")
            assert manager.is_enabled("goal") is on_before
            assert host.commands == ({"goal"} if on_before else set())
            assert cleaned == []
        else:
            assert switch("goal") is True
            assert manager.is_enabled("goal") is not on_before
            assert host.calls == ["commands", "prompt"]
            # the plugin cleans up when it is already off
            assert cleaned == ([False] if on_before else [])

    async def test_only_a_real_change_is_told(self):
        told, cleaned = [], []

        def on_disable(self):
            cleaned.append(1)
            raise RuntimeError("cleanup failed")

        manager = _manager(_plugin("p", on_disable=on_disable))
        manager.set_selection_change_callback(lambda: told.append(1))
        assert manager.disable("missing") is manager.enable("missing") is False
        assert manager.enable("p") is True and told == []
        assert manager.disable("p") is manager.disable("p") is True
        assert (len(told), len(cleaned)) == (1, 1)
        assert manager.enable("p") is True and len(told) == 2
        await manager.unload_all()
        assert len(cleaned) == 1, "to unload is not to turn off"

    def test_a_cleanup_written_async_is_reported_and_left_out(self, caplog):
        ran = []

        async def on_disable(self):
            ran.append(1)

        manager = _manager(_plugin("asyncy", on_disable=on_disable))
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            assert manager.disable("asyncy") is True
            gc.collect()
        assert ran == []
        assert "WARNING" in {record.levelname for record in caplog.records}

    def test_a_locked_plugin_stays_on(self):
        manager = _manager(_plugin("guard", refuses_disable=True))
        with pytest.raises(PluginLockedError, match="'guard' is locked"):
            manager.disable("guard")
        assert manager.is_enabled("guard")

    def test_the_folder_is_pinned_only_by_a_plugin_that_is_on(self):
        manager = _manager(_plugin("other"), _plugin("guard", pins_working_dir=True))
        assert manager.working_dir_pinned_by() == "guard"
        manager.disable("guard")
        assert manager.working_dir_pinned_by() is None

    async def test_a_removed_plugin_takes_its_commands_and_its_switch_along(self):
        def goal():
            return _plugin(
                "goal",
                contribute_user_commands={"goal": SimpleNamespace(override=True)},
            )

        manager = _manager(goal())
        host = _Host()
        host.manager = manager
        await _load(manager, _host_agent=host)
        host.refresh_user_commands()
        assert host.commands == {"goal"} and manager.collect_user_commands()[0].override
        manager.disable("goal")
        assert manager.unregister("goal") is True
        assert manager.unregister("goal") is False
        assert host.commands == set() and manager.get_plugin("goal") is None
        manager.register(goal())
        assert manager.is_enabled("goal")
