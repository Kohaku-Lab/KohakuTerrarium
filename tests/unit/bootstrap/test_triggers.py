"""Unit tests for :mod:`kohakuterrarium.bootstrap.triggers`."""

import textwrap

import pytest

from kohakuterrarium.bootstrap.triggers import create_trigger, init_triggers
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig, TriggerConfig
from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.core.trigger_manager import TriggerManager
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.modules.trigger import (
    ChannelTrigger,
)
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.modules.trigger import ContextUpdateTrigger, TimerTrigger

# ── create_trigger: builtin types ───────────────────────────────


class TestCreateTriggerBuiltin:

    def test_timer_with_immediate(self):
        cfg = TriggerConfig(type="timer", options={"interval": 1.0, "immediate": True})
        t = create_trigger(cfg, session=None, loader=None)
        assert isinstance(t, TimerTrigger)
        assert t.interval == 1.0
        assert t.immediate is True

    def test_context(self):
        cfg = TriggerConfig(type="context", prompt="ctx", options={"debounce_ms": 200})
        t = create_trigger(cfg, session=None, loader=None)
        # ``context`` resolves to a ContextUpdateTrigger with the configured
        # debounce window and prompt.
        assert isinstance(t, ContextUpdateTrigger)
        assert t.debounce_ms == 200
        assert t.prompt == "ctx"

    def test_channel(self):
        cfg = TriggerConfig(
            type="channel",
            options={"channel": "chan1", "filter_sender": "alice"},
        )
        t = create_trigger(cfg, session=None, loader=None)
        # ``channel`` resolves to a ChannelTrigger bound to the named channel
        # with the sender filter applied.
        assert isinstance(t, ChannelTrigger)
        assert t.channel_name == "chan1"
        assert t.filter_sender == "alice"


# ── create_trigger: custom ──────────────────────────────────────


class TestCreateTriggerCustom:

    def test_a_class_with_options_still_gets_the_prompt(self, tmp_path):
        """The prompt goes to the class by name, the settings into ``options``."""
        (tmp_path / "trig.py").write_text(
            textwrap.dedent("""
            from kohakuterrarium.modules.trigger import TimerTrigger

            class Feed(TimerTrigger):
                def __init__(self, options=None, **kwargs):
                    super().__init__(interval=(options or {})["every"], **kwargs)
            """),
            encoding="utf-8",
        )
        entry = TriggerConfig(
            type="custom",
            module="trig.py",
            class_name="Feed",
            prompt="wake",
            options={"every": 5},
        )
        made = create_trigger(entry, None, ModuleLoader(tmp_path), strict=True)
        assert (made.prompt, made.interval) == ("wake", 5)


# ── init_triggers ───────────────────────────────────────────────


class TestInitTriggers:

    def test_registers_triggers_without_starting(self):
        async def proc(evt):
            pass

        mgr = TriggerManager(proc)
        cfg = AgentConfig(
            name="a",
            triggers=[
                TriggerConfig(type="timer", options={"interval": 60}, name="my_timer")
            ],
        )
        init_triggers(cfg, mgr, session=None, loader=None)
        assert "my_timer" in mgr._triggers

    def test_skips_failed_triggers(self):
        async def proc(evt):
            pass

        mgr = TriggerManager(proc)
        cfg = AgentConfig(
            name="a",
            triggers=[
                TriggerConfig(type="invalid_type"),
                TriggerConfig(type="timer", options={"interval": 60}),
            ],
        )
        init_triggers(cfg, mgr, session=None, loader=None)
        # Only one survived.
        assert len(mgr._triggers) == 1

    def test_auto_id_when_no_name(self):
        async def proc(evt):
            pass

        mgr = TriggerManager(proc)
        cfg = AgentConfig(
            name="a",
            triggers=[TriggerConfig(type="timer", options={"interval": 60})],
        )
        init_triggers(cfg, mgr, session=None, loader=None)
        # The auto-id is built as ``timer_builtin`` (no class_name).
        assert "timer_builtin" in mgr._triggers


# ── strict mode ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    "item, says",
    [
        (TriggerConfig(type="tmier", prompt="tick"), r"Unknown type 'tmier'"),
        (TriggerConfig(type="custom", name="watch"), r"'watch' is missing module"),
        (
            TriggerConfig(
                type="custom", name="watch", module="./gone.py", class_name="W"
            ),
            r"Failed to load trigger 'watch': .*gone\.py",
        ),
    ],
)
def test_an_entry_that_would_be_dropped_is_an_error_in_strict_mode(
    tmp_path, item, says
):
    config = AgentConfig(name="a", agent_path=tmp_path, triggers=[item])
    with pytest.raises(ConfigError, match=says):
        Agent(config, llm=ScriptedLLM(["ok"]))

    lenient = Agent(config, llm=ScriptedLLM(["ok"]), strict=False)
    assert lenient.trigger_manager.list() == []
