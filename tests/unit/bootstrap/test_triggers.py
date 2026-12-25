"""Unit tests for :mod:`kohakuterrarium.bootstrap.triggers`."""

import textwrap

import pytest
import yaml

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


@pytest.mark.parametrize(
    ("written", "at"),
    [
        ("{daily_at: '09:00'}", {"daily_at": "09:00"}),
        # YAML makes a number of this one.
        ("{daily_at: 10:30}", {"daily_at": "10:30"}),
        ("{hourly_at: 0}", {"hourly_at": 0}),
        ("{every_minutes: 30}", {"every_minutes": 30}),
        (
            "{daily_at: '09:00', days: [last, Thursday, 5, mon, 5]}",
            {"daily_at": "09:00", "days": ["mon", "thu", 5, "last"]},
        ),
        ("{hourly_at: 0, days: 31}", {"hourly_at": 0, "days": [31]}),
        ("{days: [mon]}", "one of daily_at"),
        ("{daily_at: '09:00', days: [funday]}", "'funday' is no day; name weekdays"),
        ("{daily_at: '09:00', days: [32]}", "32 is no day"),
        ("{daily_at: '09:00', days: []}", "no day is named"),
        ("{}", "one of daily_at"),
        ("{daily_at: '09:00', hourly_at: 5}", "one of daily_at"),
        ("{daily_at: '25:00'}", "00:00 to 23:59"),
        ("{daily_at: morning}", "00:00 to 23:59"),
        ("{hourly_at: 60}", "0 to 59"),
        ("{every_minutes: 0}", "1 to 1440"),
        ("{every_minutes: true}", "1 to 1440"),
    ],
)
def test_a_schedule_of_a_config(written, at):
    """A wrong time must be told, not end the trigger while it runs."""
    entry = TriggerConfig(
        type="schedule", options=yaml.safe_load(written), prompt="Look"
    )
    if isinstance(at, str):
        with pytest.raises(ConfigError, match=at):
            create_trigger(entry, session=None, loader=None)
        return
    made = create_trigger(entry, session=None, loader=None).to_resume_dict()
    given = {key: value for key, value in made.items() if value is not None}
    assert given == {**at, "prompt": "Look"}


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
