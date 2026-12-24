"""
Create configured triggers and register them without starting them.

Unknown type names resolve through installed package manifests, allowing
packaged triggers to be referenced without repeating module and class paths.
"""

import re
from datetime import datetime
from typing import Any

from kohakuterrarium.bootstrap.packaged import from_package
from kohakuterrarium.bootstrap.problems import config_note, config_problem
from kohakuterrarium.core.config.check.creature import TRIGGERS_WITH_NEEDS
from kohakuterrarium.core.config.check.notes import shared_names
from kohakuterrarium.core.config.check.wording import A_NAME, is_name, wrong_kind
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.loader import (
    CodeLeftOutError,
    ModuleLoader,
    Part,
    make_instance,
    takes_option,
)
from kohakuterrarium.core.session import Session
from kohakuterrarium.core.trigger_manager import TriggerManager
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.modules.trigger import (
    BaseTrigger,
    ChannelTrigger,
    ContextUpdateTrigger,
    SchedulerTrigger,
    TimerTrigger,
)
from kohakuterrarium.packages.resolve import resolve_package_trigger
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.near_words import close_to

logger = get_logger(__name__)

_TYPES = ("timer", "schedule", "context", "channel", "custom", "package")
# How a schedule says its time, with the lowest and the highest number.
_TIMES = {"daily_at": None, "hourly_at": (0, 59), "every_minutes": (1, 24 * 60)}
_CLOCK = re.compile(r"([01]?\d|2[0-3]):[0-5]\d")
A_TRIGGER = Part("trigger", BaseTrigger, ("wait_for_trigger",))


def create_trigger(
    trigger_config: Any,
    session: Session | None,
    loader: ModuleLoader | None,
    *,
    strict: bool = False,
) -> BaseTrigger | None:
    """Create one built-in, custom, or package-resolved trigger.

    An entry that cannot be used raises :class:`ConfigError` in strict mode and
    is None otherwise.
    """
    trigger_config = from_package(trigger_config, resolve_package_trigger)
    shown = trigger_config.name or trigger_config.type
    match trigger_config.type:
        case "timer":
            return TimerTrigger(
                interval=trigger_config.options.get("interval", 60.0),
                prompt=trigger_config.prompt,
                immediate=trigger_config.options.get("immediate", False),
            )

        case "schedule":
            return SchedulerTrigger(
                prompt=trigger_config.prompt, **_schedule(trigger_config.options)
            )

        case "context":
            return ContextUpdateTrigger(
                prompt=trigger_config.prompt,
                debounce_ms=trigger_config.options.get("debounce_ms", 100),
            )

        case "channel":
            channel = trigger_config.options.get("channel", "")
            if not is_name(channel):
                example = TRIGGERS_WITH_NEEDS["channel"][1]
                wrong = wrong_kind("triggers: channel", channel, A_NAME, example)
                raise ConfigError(wrong)
            return ChannelTrigger(
                channel_name=channel,
                prompt=trigger_config.prompt,
                filter_sender=trigger_config.options.get("filter_sender"),
                session=session,
            )

        case "custom" | "package":
            if not trigger_config.module or not trigger_config.class_name:
                config_problem(
                    strict,
                    (
                        f"No installed package has a trigger {shown!r}"
                        if trigger_config.type == "package"
                        and not trigger_config.module
                        else f"Custom trigger {shown!r} is missing module or class"
                    ),
                )
                return None
            return _load_trigger(
                trigger_config,
                loader,
                module=trigger_config.module,
                class_name=trigger_config.class_name,
                module_type=trigger_config.type,
                strict=strict,
            )

        case _:
            # Bare names resolve through package manifests before being rejected.
            package_match = resolve_package_trigger(trigger_config.type)
            if package_match is None:
                config_problem(
                    strict,
                    _unknown_type(trigger_config),
                )
                return None
            module, class_name = package_match
            return _load_trigger(
                trigger_config,
                loader,
                module=module,
                class_name=class_name,
                module_type="package",
                strict=strict,
            )


def _schedule(options: dict[str, Any]) -> dict[str, Any]:
    """The one time of a schedule, as its trigger takes it; else a ConfigError."""
    example = TRIGGERS_WITH_NEEDS["schedule"][1]
    given = {key: options[key] for key in _TIMES if options.get(key) is not None}
    if len(given) != 1:
        found = ", ".join(given) or "none"
        raise ConfigError(
            f"A schedule needs one of {', '.join(_TIMES)}, but it has {found}; "
            f"write for example `{example}`"
        )
    key, value = next(iter(given.items()))
    if key == "daily_at":
        # YAML reads 10:30 without quotes as a number: the minutes since midnight.
        if type(value) is int and 0 <= value < 24 * 60:
            value = f"{value // 60:02}:{value % 60:02}"
        if not isinstance(value, str) or not _CLOCK.fullmatch(value):
            wanted = "a time from 00:00 to 23:59"
            raise ConfigError(wrong_kind(f"triggers: {key}", value, wanted, example))
    else:
        first, last = _TIMES[key]
        if type(value) is not int or not first <= value <= last:
            wanted = f"a whole number from {first} to {last}"
            raise ConfigError(wrong_kind(f"triggers: {key}", value, wanted))
    return {key: value}


def _unknown_type(trigger_config: Any) -> str:
    """Why no trigger can be made of an entry whose type nobody provides."""
    kind = trigger_config.type
    if not kind:
        named = f" {trigger_config.name!r}" if trigger_config.name else ""
        return (
            f"The trigger{named} has no `type`; write for example "
            "`- {type: timer, interval: 60}`"
        )
    meant = close_to(kind, _TYPES)
    hint = f"did you mean {meant!r}?" if meant else f"KT has {', '.join(_TYPES)}"
    return (
        f"Unknown type {kind!r} for a trigger, and no installed package has it; {hint}"
    )


def _load_trigger(
    trigger_config: Any,
    loader: ModuleLoader | None,
    *,
    module: str,
    class_name: str,
    module_type: str,
    strict: bool,
) -> BaseTrigger | None:
    """Load a trigger from its module."""
    shown = trigger_config.name or trigger_config.type
    if loader is None:
        config_problem(strict, f"No module loader available for trigger {shown!r}")
        return None
    try:
        cls = loader.load_class(module, class_name, module_type)
        options, prompt = trigger_config.options, trigger_config.prompt
        if takes_option(cls, "prompt") and "prompt" not in options:
            trigger = make_instance(cls, options, prompt=prompt)
        else:
            if prompt is not None:
                options = {"prompt": prompt, **options}
            trigger = make_instance(cls, options)
        if not A_TRIGGER.fits(trigger):
            place = loader.module_file(module, module_type) or module
            raise A_TRIGGER.no_fit(class_name, place)
        return trigger
    except CodeLeftOutError as e:
        logger.info("Trigger left out", trigger=shown, reason=str(e))
        return None
    except Exception as e:
        config_problem(strict, f"Failed to load trigger {shown!r}: {e}", cause=e)
        return None


def _trigger_ids(entries: list[Any]) -> list[Any]:
    """The id of each trigger: its name, else its kind, numbered from the second on."""
    taken = {entry.name for entry in entries if is_name(entry.name)}
    ids = []
    for entry in entries:
        made = kind = f"{entry.type}_{entry.class_name or 'builtin'}"
        number = 1
        while made in taken:
            number += 1
            made = f"{kind}_{number}"
        if not entry.name:
            taken.add(made)
        ids.append(entry.name or made)
    return ids


def init_triggers(
    config: AgentConfig,
    trigger_manager: TriggerManager,
    session: Session | None,
    loader: ModuleLoader | None,
    *,
    strict: bool = False,
) -> None:
    """Register configured triggers for later manager-controlled startup."""
    for note in shared_names(entry.name for entry in config.triggers):
        # The notes of a config file are told already.
        if not any(known.endswith(note) for known in config.notes):
            config_note(note, agent_name=config.name)
    ids = _trigger_ids(config.triggers)
    for trigger_config, trigger_id in zip(config.triggers, ids):
        trigger = create_trigger(trigger_config, session, loader, strict=strict)
        if trigger:
            name = trigger_config.name
            if name and not is_name(name):
                raise ConfigError(wrong_kind("triggers: name", name, A_NAME))
            # Direct registration is safe because startup occurs later.
            trigger_manager._triggers[trigger_id] = trigger
            trigger_manager._created_at[trigger_id] = datetime.now()
            logger.debug(
                "Registered trigger",
                trigger_id=trigger_id,
                trigger_type=trigger_config.type,
            )
