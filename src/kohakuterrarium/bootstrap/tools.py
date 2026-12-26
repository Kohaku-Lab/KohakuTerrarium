"""
Resolve configured tools and register them with the agent.

Strict mode rejects misconfigured tools; lenient interactive construction logs
and skips them.
"""

from pathlib import Path
from typing import Any

from kohakuterrarium.bootstrap.packaged import from_package
from kohakuterrarium.bootstrap.problems import config_note, config_problem
from kohakuterrarium.bootstrap.unknown import (
    TOOL_TYPES,
    no_builtin_tool,
    no_package_tool,
)
from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.loader import (
    CodeLeftOutError,
    ModuleLoader,
    ModuleLoadError,
    Part,
)
from kohakuterrarium.core.memory.model import FORMER_TOOL_NAME, TOOL_NAME
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.llm.tools.request_replay import validate_request_replay
from kohakuterrarium.modules.tool.base import BaseTool, ToolConfig, not_a_tool
from kohakuterrarium.modules.tool.origin import BUILTIN_ORIGIN, ToolOrigin
from kohakuterrarium.modules.tool.runtime_options import ToolOptionUnavailableError
from kohakuterrarium.modules.trigger.base import BaseTrigger
from kohakuterrarium.modules.trigger.callable import CallableTriggerTool
from kohakuterrarium.modules.trigger.universal import list_universal_trigger_classes
from kohakuterrarium.packages.resolve import (
    package_for_module,
    package_ref,
    resolve_package_tool,
)
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.tool_names import REMOVED_TOOLS

logger = get_logger(__name__)

A_TOOL = Part("tool", BaseTool, ("execute",))


def _coerce_tool_config_value(key: str, value: Any) -> Any:
    """Normalize typed ToolConfig fields loaded from serialized values."""
    if key == "max_output":
        try:
            coerced = int(value)
        except (TypeError, ValueError):
            raise ValueError(f"max_output must be an integer, got {value!r}")
        if coerced < 0:
            raise ValueError("max_output must be >= 0")
        return coerced
    if key in ("timeout", "background_after"):
        try:
            coerced_float = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{key} must be numeric, got {value!r}")
        if coerced_float < 0:
            raise ValueError(f"{key} must be >= 0")
        return coerced_float
    return value


# Trigger tools are addressed by each universal trigger's setup name.
def _universal_trigger_classes() -> list[type[BaseTrigger]]:
    return list_universal_trigger_classes()


def _lookup_trigger_class(name: str) -> type[BaseTrigger] | None:
    for cls in _universal_trigger_classes():
        if cls.setup_tool_name == name:
            return cls
    return None


def create_tool(
    tool_config: Any,
    loader: ModuleLoader | None,
    *,
    strict: bool = False,
) -> BaseTool | None:
    """Create one built-in, trigger-backed, custom, or package tool.

    Lenient mode returns ``None`` on failure; strict mode raises
    :class:`ConfigError`. In both, a tool without the key of its service is made and
    noted, and :class:`CodeLeftOutError` is raised for a tool that a creature without
    commands does not get.
    """
    tool_config = from_package(tool_config, resolve_package_tool)
    raw_options = dict(tool_config.options or {})
    replay_override = None
    if "request_replay" in raw_options:
        try:
            replay_override = validate_request_replay(raw_options.pop("request_replay"))
        except ValueError as exc:
            config_problem(
                strict, f"Invalid config value for tool {tool_config.name!r}: {exc}"
            )
            return None
    match tool_config.type:
        case "builtin":
            tool_cfg_keys = {
                "timeout",
                "background_after",
                "max_output",
                "working_dir",
                "env",
                "notify_controller_on_background_complete",
            }
            tool_cfg_values = {}
            try:
                for key in list(raw_options):
                    if key in tool_cfg_keys:
                        tool_cfg_values[key] = _coerce_tool_config_value(
                            key, raw_options.pop(key)
                        )
            except ValueError as exc:
                config_problem(
                    strict,
                    f"Invalid config value for tool " f"{tool_config.name!r}: {exc}",
                    tool_name=tool_config.name,
                )
                return None
            tool_cfg = ToolConfig(
                **tool_cfg_values,
                doc_mode=tool_config.doc_mode,
                extra=raw_options,
                request_replay=replay_override,
            )
            tool = get_builtin_tool(tool_config.name, config=tool_cfg)
            if tool is None:
                config_problem(
                    strict,
                    no_builtin_tool(tool_config.name),
                    tool_name=tool_config.name,
                )
            else:
                try:
                    tool.validate_runtime_options()
                except ToolOptionUnavailableError as exc:
                    config_note(
                        f"The options of the tool {tool_config.name!r} do not work: "
                        f"{exc}",
                        tool_name=tool_config.name,
                    )
                except ValueError as exc:
                    config_problem(
                        strict,
                        f"The options of the tool {tool_config.name!r} do not work: "
                        f"{exc}",
                        tool_name=tool_config.name,
                    )
            return tool

        case "trigger":
            trigger_cls = _lookup_trigger_class(tool_config.name)
            if trigger_cls is None:
                available = ", ".join(
                    cls.setup_tool_name for cls in _universal_trigger_classes()
                )
                config_problem(
                    strict,
                    f"Unknown setup-able trigger {tool_config.name!r} "
                    f"(available: {available})",
                    tool_name=tool_config.name,
                )
                return None
            tool = CallableTriggerTool(trigger_cls)
            tool.config.request_replay = replay_override
            tool.config.doc_mode = tool_config.doc_mode
            return tool

        case "custom" | "package":
            if not tool_config.module or not tool_config.class_name:
                config_problem(
                    strict,
                    (
                        no_package_tool(tool_config.name)
                        if tool_config.type == "package" and not tool_config.module
                        else f"Custom tool {tool_config.name!r} is missing "
                        "module or class"
                    ),
                    tool_name=tool_config.name,
                )
                return None
            if loader is None:
                config_problem(
                    strict,
                    f"No module loader available for custom tool "
                    f"{tool_config.name!r}",
                    tool_name=tool_config.name,
                )
                return None
            try:
                tool = loader.load_instance(
                    module_path=tool_config.module,
                    class_name=tool_config.class_name,
                    module_type=tool_config.type,
                    options=raw_options,
                    part=A_TOOL,
                )
                if why := not_a_tool(tool):
                    raise ModuleLoadError(why)
                tool.made_with = raw_options
                if replay_override is not None:
                    if isinstance(tool, BaseTool):
                        tool.config.request_replay = replay_override
                    else:
                        tool.request_replay = replay_override
                if tool_config.doc_mode and isinstance(tool, BaseTool):
                    tool.config.doc_mode = tool_config.doc_mode
                return tool
            except CodeLeftOutError:
                raise
            except (ModuleLoadError, TypeError) as e:
                config_problem(
                    strict,
                    f"Failed to load custom tool {tool_config.name!r}: {e}",
                    cause=e,
                    tool_name=tool_config.name,
                )
                return None

        case _:
            config_problem(
                strict,
                f"Unknown tool type {tool_config.type!r} for tool "
                f"{tool_config.name!r}; the types are {TOOL_TYPES}",
                tool_type=tool_config.type,
            )
            return None


def config_tool_origin(tool_config: Any, config: AgentConfig) -> ToolOrigin:
    """Origin of a tool declared in a creature config.

    ``package`` and ``custom`` tools shipped by an installed package are
    ``package:<pkg>``; other ``custom`` tools are ``custom:<creature>``; a
    ``package`` module no installed package claims is labelled by its
    top-level module name. Built-in and trigger tools are ``builtin``.
    """
    tool_config = from_package(tool_config, resolve_package_tool)
    return module_origin(tool_config.type, tool_config.module or "", config)


def module_origin(kind: str, module: str, config: AgentConfig) -> ToolOrigin:
    """Origin of an entry of the type ``kind`` whose code is ``module``."""
    match kind:
        case "package":
            name = package_for_module(module) or module.split(".", 1)[0]
            return ToolOrigin("package", name)
        case "custom":
            name = _package_for_file(module, config.agent_path)
            if name:
                return ToolOrigin("package", name)
            return ToolOrigin("custom", config.name or "")
        case _:
            return BUILTIN_ORIGIN


def _package_for_file(module: str, agent_path: Path | None) -> str:
    """Installed package holding a custom tool file; empty when none does."""
    if module.startswith("@"):
        return module[1:].split("/", 1)[0]
    if not module:
        return ""
    path = Path(module).expanduser()
    if not path.is_absolute():
        if agent_path is None:
            return ""
        path = Path(agent_path) / path
    ref = package_ref(path)
    if ref is None:
        return ""
    return ref[1:].split("/", 1)[0]


def init_tools(
    config: AgentConfig,
    registry: Registry,
    loader: ModuleLoader | None,
    *,
    strict: bool = False,
) -> None:
    """Create and register configured tools, honoring strict failure semantics."""
    for tool_config in config.tools:
        if is_removed(tool_config):
            logger.info("Tool no longer exists", tool_name=tool_config.name)
            continue
        try:
            tool = create_tool(tool_config, loader, strict=strict)
        except CodeLeftOutError as exc:
            registry.left_out.add(tool_config.name)
            logger.info("Tool left out", tool_name=tool_config.name, reason=str(exc))
            continue
        if tool and not _joined(registry, tool):
            registry.register_tool(tool, origin=config_tool_origin(tool_config, config))
    if wants_memory_tool(config):
        registry.register_tool(get_builtin_tool(TOOL_NAME), origin=BUILTIN_ORIGIN)


def is_removed(tool_config: Any) -> bool:
    """Whether a configuration names a built-in tool that KT had once."""
    return tool_config.type == "builtin" and tool_config.name in REMOVED_TOOLS


def removed_tools(config: AgentConfig, registry: Registry) -> list[str]:
    """One line for each tool the config names that KT had once."""
    gone = [tool.name for tool in config.tools if is_removed(tool)]
    can_ask = registry.get_tool("ask") is not None
    hint = "" if can_ask else "; add `ask` if the creature should ask the user"
    return [f"`{name}` no longer exists and is left out{hint}" for name in gone]


def _joined(registry: Registry, tool: BaseTool) -> bool:
    """Whether a tool listed before under another of its names now covers ``tool``."""
    listed = registry.get_tool(tool.tool_name)
    join = getattr(listed, "join", None)
    if type(listed) is not type(tool) or not callable(join):
        return False
    join(tool)
    return True


def wants_memory_tool(config: AgentConfig) -> bool:
    """Whether a creature gets the memory tool without listing it.

    One that lists the tool, or its former name, keeps what it lists.
    """
    listed = {tool.name for tool in config.tools}
    return config.memory.get("enabled", True) and not listed & {
        TOOL_NAME,
        FORMER_TOOL_NAME,
    }
