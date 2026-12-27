"""Unit tests for :mod:`kohakuterrarium.builtins.plugins.budget.plugin`."""

from collections.abc import Awaitable

import pytest

from kohakuterrarium.builtins.plugins.budget.plugin import BudgetPlugin
from kohakuterrarium.core.budget import AlarmState
from kohakuterrarium.llm.cost import no_cost
from kohakuterrarium.modules.plugin.base import PluginBlockError, PluginContext
from kohakuterrarium.modules.plugin.option_validation import PluginOptionError


class TestBudgetAlarmInjection:
    async def test_inserts_alarms_after_all_leading_system_messages(self):
        plugin = BudgetPlugin(turn_budget=[1, 9])
        await plugin.post_llm_call([], "", {})
        messages = [
            {"role": "system", "content": "framework"},
            {"role": "system", "content": "creature"},
            {"role": "user", "content": "continue"},
        ]

        result = await plugin.pre_llm_call(messages)

        assert [message["role"] for message in result] == [
            "system",
            "system",
            "user",
            "user",
        ]
        assert result[:2] == messages[:2]
        assert result[2]["content"].startswith("[budget] 1 of 9 ")
        assert result[3:] == messages[2:]
        assert await plugin.pre_llm_call(messages) is None

    async def test_the_note_about_tools_comes_with_the_result_that_reached_it(self):
        plugin = BudgetPlugin(tool_call_budget=[1, 9])
        await plugin.post_llm_call([], "", {})
        await plugin.post_tool_execute(None)
        [note] = await plugin.pre_llm_call([])
        assert "1 of 9 " in note["content"]


class TestBudgetReconfigure:
    async def test_updates_preserve_usage_and_recompute_gate(self):
        plugin = BudgetPlugin(tool_call_budget={"soft": 2, "hard": 5})
        for _ in range(4):
            await plugin.post_tool_execute(None)
        plugin.set_options({"tool_call_budget": {"soft": 3, "hard": 6}})
        assert plugin.budgets.tool_call.used == 4
        await plugin.pre_tool_execute({})
        plugin.set_options({"tool_call_budget": {"soft": 1, "hard": 3}})
        with pytest.raises(PluginBlockError):
            await plugin.pre_tool_execute({})
        plugin.set_options({"tool_call_budget": {"soft": 8, "hard": 10}})
        assert plugin.budgets.tool_call.used == 4
        assert plugin.budgets.tool_call.last_alarm is AlarmState.OK
        await plugin.pre_tool_execute({})
        assert await plugin.pre_llm_call([]) is None

    async def test_a_change_of_another_limit_loses_no_note(self):
        limit = {"soft": 1, "hard": 9}
        plugin = BudgetPlugin(turn_budget=limit, tool_call_budget=limit)
        await plugin.post_llm_call([], "", {})
        await plugin.post_tool_execute(None)
        plugin.set_options({"walltime_budget": {"hard": 20}})
        plugin.set_options({})
        notes = []
        for _ in range(3):
            notes += [row["content"] for row in await plugin.pre_llm_call([]) or []]
            await plugin.post_llm_call([], "", {})
        assert len(notes) == 2 and all("1 of 9 " in note for note in notes)

    async def test_changed_axis_replaces_stale_alarm_once(self):
        plugin = BudgetPlugin(turn_budget={"soft": 1, "hard": 2})
        await plugin.post_llm_call([], "", {})
        plugin.set_options({"turn_budget": {"hard": 1}})
        messages = await plugin.pre_llm_call([])
        assert len(messages) == 1
        assert "tools have stopped" in messages[0]["content"]
        assert await plugin.pre_llm_call([]) is None

    @pytest.mark.parametrize("disabled", [None, {"hard": 0}])
    async def test_disable_reenable_preserves_accounted_usage(self, disabled):
        plugin = BudgetPlugin(tool_call_budget={"hard": 3})
        for _ in range(3):
            await plugin.post_tool_execute(None)
        plugin.set_options({"tool_call_budget": disabled})
        assert plugin.budgets is None
        await plugin.pre_tool_execute({})
        await plugin.post_tool_execute(None)
        plugin.set_options({"tool_call_budget": {"hard": 3}})
        assert plugin.budgets.tool_call.used == 3
        with pytest.raises(PluginBlockError):
            await plugin.pre_tool_execute({})

    @pytest.mark.parametrize(
        "changes",
        [
            {"tool_call_budget": {"hard": "bad"}},
            {"tool_call_budget": {"hard": float("nan")}},
            {"tool_call_budget": {"hard": ["bad"]}, "turn_budget": {"hard": 7}},
            {"unknown": 3},
        ],
    )
    def test_invalid_update_is_atomic(self, changes):
        plugin = BudgetPlugin(tool_call_budget={"hard": 3})
        plugin.budgets.tick(tool_calls=2)
        before = plugin.budgets.snapshot()
        options = plugin.get_options()
        with pytest.raises(PluginOptionError):
            plugin.set_options(changes)
        assert plugin.get_options() == options
        assert plugin.budgets.snapshot() == before


def _of_creature(plugin: BudgetPlugin, cost: dict, states: dict) -> Awaitable[None]:
    """Load the plugin into a creature whose session has cost ``cost``."""

    class Context(PluginContext):
        uncounted = ("", "")

        async def cost(self) -> dict:
            return {**no_cost(), **cost}

        def get_state(self, key: str):
            return states.get(key)

        def set_state(self, key: str, value) -> None:
            states[key] = value

    return plugin.on_load(Context())


class TestMoney:
    @pytest.mark.parametrize("outside", [True, False])
    @pytest.mark.parametrize("limit", [5.0, None])
    async def test_a_program_of_its_own_is_said_to_be_stopped_only_between_turns(
        self, outside, limit
    ):
        plugin = BudgetPlugin(cost_budget={"hard": limit} if limit else None)
        host = type("Host", (), {"is_external_creature": outside})()
        await plugin.on_load(PluginContext(_host_agent=host))
        found = [gap["what"] for gap in plugin.gaps()]
        assert found == (["cost_turn"] if outside and limit else [])

    @pytest.mark.parametrize(
        ("option", "reminds", "stops"),
        [
            (None, False, False),
            ({}, False, False),
            ({"hard": 0}, False, False),
            ([0, 0], False, False),
            ({"soft": 1}, True, False),
            ({"hard": 5}, False, True),
            ([4, 5], False, True),
            ({"soft": 4.0, "hard": 5.0}, False, True),
            ({"soft": 4.0, "hard": 5.13}, True, False),
        ],
    )
    async def test_what_an_option_does_at_five_dollars_and_twelve_cents(
        self, option, reminds, stops
    ):
        """A limit that is not set must not stop anybody, one that is set must."""
        plugin = BudgetPlugin(cost_budget=option)
        await _of_creature(plugin, {"cost_usd": 6.12, "covered_usd": 1}, {})
        stop = await plugin.on_request()
        assert (stop is not None) is stops
        # No request follows a stop, so there is nobody to remind.
        if stop is None:
            read = await plugin.pre_llm_call([]) or []
            assert any("$5.12" in row["content"] for row in read) is reminds
        assert plugin.allow_more() is stops

    @pytest.mark.parametrize(
        ("used", "limit"), [(5.0, 10.0), (5.12, 10.0), (10.0, 15.0), (23.4, 25.0)]
    )
    async def test_more_reaches_above_what_is_used_and_is_kept(self, used, limit):
        """One press must be enough, however far the last request went past the limit."""
        cost, states = {"cost_usd": used}, {}
        plugin = BudgetPlugin(cost_budget={"soft": 4, "hard": 5})
        await _of_creature(plugin, cost, states)
        offered = float((await plugin.on_request()).parts["more"])
        assert 5 + offered == limit
        assert plugin.allow_more()
        assert await plugin.on_request() is None

        resumed = BudgetPlugin(cost_budget={"soft": 4, "hard": 5})
        await _of_creature(resumed, cost, states)
        assert await resumed.on_request() is None
        cost["cost_usd"] = limit
        assert await resumed.on_request() is not None

        # One set in the settings comes only after the plugin was loaded.
        cost["cost_usd"] = used
        later = BudgetPlugin()
        await _of_creature(later, cost, states)
        later.set_options({"cost_budget": {"soft": 4, "hard": 5}})
        assert await later.on_request() is None

        # Another limit is meant as it is written.
        changed = BudgetPlugin(cost_budget={"hard": used})
        await _of_creature(changed, cost, states)
        assert await changed.on_request() is not None
