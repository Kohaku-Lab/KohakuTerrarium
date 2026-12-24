"""
Create configured triggers and register them without starting them.

Unknown type names resolve through installed package manifests, allowing
packaged triggers to be referenced without repeating module and class paths.
"""

from datetime import datetime
from typing import Any

from kohakuterrarium.bootstrap.packaged import from_package
from kohakuterrarium.bootstrap.problems import config_problem
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.loader import CodeLeftOutError, ModuleLoader, ModuleLoadError
from kohakuterrarium.core.session import Session
from kohakuterrarium.core.trigger_manager import TriggerManager
from kohakuterrarium.modules.trigger import (
    BaseTrigger,
    ChannelTrigger,
    ContextUpdateTrigger,
    TimerTrigger,
)
from kohakuterrarium.packages.resolve import resolve_package_trigger
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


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

        case "context":
            return ContextUpdateTrigger(
                prompt=trigger_config.prompt,
                debounce_ms=trigger_config.options.get("debounce_ms", 100),
            )

        case "channel":
            return ChannelTrigger(
                channel_name=trigger_config.options.get("channel", ""),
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
                    f"Unknown type {trigger_config.type!r} for trigger {shown!r}",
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
        return loader.load_instance(
            module_path=module,
            class_name=class_name,
            module_type=module_type,
            options={"prompt": trigger_config.prompt, **trigger_config.options},
        )
    except CodeLeftOutError as e:
        logger.info("Trigger left out", trigger=shown, reason=str(e))
        return None
    except ModuleLoadError as e:
        config_problem(strict, f"Failed to load trigger {shown!r}: {e}", cause=e)
        return None


def init_triggers(
    config: AgentConfig,
    trigger_manager: TriggerManager,
    session: Session | None,
    loader: ModuleLoader | None,
    *,
    strict: bool = False,
) -> None:
    """Register configured triggers for later manager-controlled startup."""
    for trigger_config in config.triggers:
        trigger = create_trigger(trigger_config, session, loader, strict=strict)
        if trigger:
            # Explicit names provide stable identity across inheritance and resume.
            trigger_id = (
                trigger_config.name
                or f"{trigger_config.type}_{trigger_config.class_name or 'builtin'}"
            )
            # Direct registration is safe because startup occurs later.
            trigger_manager._triggers[trigger_id] = trigger
            trigger_manager._created_at[trigger_id] = datetime.now()
            logger.debug(
                "Registered trigger",
                trigger_id=trigger_id,
                trigger_type=trigger_config.type,
            )
