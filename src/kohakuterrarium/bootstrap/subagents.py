"""
Resolve and register configured sub-agents.
"""

from typing import Any

from kohakuterrarium.bootstrap.problems import config_problem
from kohakuterrarium.builtins.subagent_catalog import get_builtin_subagent_config
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.loader import CodeLeftOutError, ModuleLoader, ModuleLoadError
from kohakuterrarium.modules.subagent import SubAgentManager
from kohakuterrarium.modules.subagent.config import (
    SubAgentConfig,
    warn_interactive_ignored,
    warn_output_to_ignored,
    warn_return_as_context_ignored,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _apply_option_overrides(config: SubAgentConfig, options: dict[str, Any]) -> None:
    """Apply creature-level overrides regardless of the config's source."""
    if options.get("extra_prompt"):
        config.extra_prompt = options["extra_prompt"]
    if options.get("extra_prompt_file"):
        config.extra_prompt_file = options["extra_prompt_file"]
    for field_name in (
        "default_plugins",
        "plugins",
        "compact",
        "model",
        "max_turns",
        "timeout",
    ):
        if field_name in options:
            setattr(config, field_name, options[field_name])
    if "notify_controller_on_background_complete" in options:
        config.notify_controller_on_background_complete = bool(
            options["notify_controller_on_background_complete"]
        )


def _own_definition(item: Any) -> str:
    """The fields with which an entry describes a sub-agent of its own."""
    fields = [
        key
        for key in ("prompt", "system_prompt", "prompt_file")
        if item.options.get(key)
    ]
    fields += [key for key in ("module", "tools") if getattr(item, key)]
    return ", ".join(f"`{key}`" for key in fields)


def create_subagent_config(
    item: Any,
    loader: ModuleLoader | None,
    *,
    strict: bool = False,
) -> SubAgentConfig | None:
    """Resolve a builtin, module-backed, or inline sub-agent config.

    An entry that cannot be used raises :class:`ConfigError` in strict mode and
    is None otherwise. The bare name of an unknown builtin is None in both.
    """
    if item.interactive:
        warn_interactive_ignored(item.name)
    # An inline entry passes its options to SubAgentConfig, which reports them.
    inline = item.type != "builtin" and not (item.module and item.config_name)
    if not inline and any(
        item.options.get(key) is not None for key in ("output_to", "output_module")
    ):
        warn_output_to_ignored(item.name)
    if not inline and item.options.get("return_as_context"):
        warn_return_as_context_ignored(item.name)
    match item.type:
        case "builtin":
            config = get_builtin_subagent_config(item.name)
            if config is None:
                if own := _own_definition(item):
                    config_problem(
                        strict,
                        f"Sub-agent {item.name!r} defines {own} but is not a "
                        "built-in one; add `type: custom` to the entry",
                        subagent_name=item.name,
                    )
                    return None
                logger.warning(
                    f"Skipping unavailable builtin sub-agent {item.name!r}. "
                    "The remaining configuration will still load. Update kt-biome "
                    "or remove this entry; use explore/critic for bounded inspection "
                    "and graph creatures for substantial delegated work.",
                    subagent_name=item.name,
                )
                return None

            _apply_option_overrides(config, item.options)

            return config

        case "custom" | "package":
            # Module-backed entries use their named config object as the base.
            if item.module and item.config_name:
                if loader is None:
                    config_problem(
                        strict,
                        "No module loader available for custom sub-agent "
                        f"{item.name!r}",
                        subagent_name=item.name,
                    )
                    return None
                try:
                    config = loader.load_config_object(
                        module_path=item.module,
                        object_name=item.config_name,
                        module_type=item.type,
                    )
                except CodeLeftOutError as e:
                    logger.info(
                        "Sub-agent left out", subagent_name=item.name, reason=str(e)
                    )
                    return None
                except ModuleLoadError as e:
                    config_problem(
                        strict,
                        f"Failed to load custom sub-agent {item.name!r}: {e}",
                        cause=e,
                        subagent_name=item.name,
                    )
                    return None
                # Inline options override module defaults just as they do built-ins.
                _apply_option_overrides(config, item.options)
                return config

            # A custom entry without a module is a self-contained YAML config.
            config_dict = {
                "name": item.name,
                "description": item.description or f"{item.name} sub-agent",
                "tools": item.tools,
                "can_modify": item.can_modify,
                **item.options,
            }
            return SubAgentConfig.from_dict(config_dict)

        case _:
            config_problem(
                strict,
                f"Unknown type {item.type!r} for sub-agent {item.name!r}",
                subagent_name=item.name,
            )
            return None


def init_subagents(
    config: AgentConfig,
    subagent_manager: SubAgentManager,
    loader: ModuleLoader | None,
    *,
    strict: bool = False,
) -> None:
    """Register every sub-agent the config enables."""
    if config.fork_enabled and not any(
        item.name == "fork" for item in config.subagents
    ):
        fork = get_builtin_subagent_config("fork")
        subagent_manager.register(fork)
    for subagent_item in config.subagents:
        if subagent_item.name == "fork" and not config.fork_enabled:
            continue
        sa_config = create_subagent_config(subagent_item, loader, strict=strict)
        if sa_config:
            subagent_manager.register(sa_config)

    if subagent_manager.list_subagents():
        logger.info(
            "Sub-agents registered",
            subagents=subagent_manager.list_subagents(),
        )
