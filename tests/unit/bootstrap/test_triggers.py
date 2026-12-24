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

# ── create_trigger: builtin types ───────────────────────────────


class TestCreateTriggerBuiltin:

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


def _registered(*entries):
    async def proc(evt):
        pass

    manager = TriggerManager(proc)
    config = AgentConfig(name="a", triggers=list(entries))
    init_triggers(config, manager, session=None, loader=None)
    return {info.trigger_id: info.trigger_type for info in manager.list()}


def _timer(name=None):
    return TriggerConfig(type="timer", name=name)


def test_every_trigger_without_a_name_runs_under_an_id_of_its_own():
    context = TriggerConfig(type="context")
    ids = _registered(_timer(), context, _timer(), _timer("tick"), _timer(), context)
    assert list(ids) == [
        "timer_builtin",
        "context_builtin",
        "timer_builtin_2",
        "tick",
        "timer_builtin_3",
        "context_builtin_2",
    ]


def test_a_name_that_somebody_gave_is_never_taken_or_changed(caplog):
    ids = _registered(_timer(), _timer(), _timer("timer_builtin_2"))
    assert list(ids) == ["timer_builtin", "timer_builtin_3", "timer_builtin_2"]
    assert "timer_builtin_2" not in caplog.text
    ids = _registered(_timer("tick"), TriggerConfig(type="context", name="tick"))
    assert ids == {"tick": "ContextUpdateTrigger"} and "'tick'" in caplog.text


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
