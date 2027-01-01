"""
Configuration loading and validation for KohakuTerrarium agents.

Supports YAML, JSON, and TOML formats with environment variable interpolation.
"""

import json
import os
from pathlib import Path
from typing import Any

import yaml

from kohakuterrarium.errors import (
    ConfigError,
    ConfigNotFoundError,
    PackageNotInstalledError,
)
from kohakuterrarium.core.config.attention import by_name
from kohakuterrarium.core.config.check.creature import check_creature, check_paths
from kohakuterrarium.core.config.check.notes import creature_notes
from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.wording.config_values import (
    A_MAPPING,
    A_NUMBER,
    A_TEXT,
    at_place,
    is_number,
    told_with,
    wrong_kind,
    parsed,
)
from kohakuterrarium.core.config.creature_servers import is_switch
from kohakuterrarium.core.config.files import CONFIG_NAMES, with_found_files
from kohakuterrarium.core.config.history import move_former_embedding
from kohakuterrarium.core.config.merge import (
    FALLBACKS,
    merge_configs as _merge_configs,
    model_settings,
    with_shared_servers,
    with_written_names,
)
from kohakuterrarium.core.config.types import (
    AgentConfig,
    InputConfig,
    OutputConfig,
    OutputConfigItem,
    SpawnConfig,
    SubAgentConfigItem,
    ToolConfigItem,
    TriggerConfig,
    UNLIMITED,
)
from kohakuterrarium.core.config.resolve import (
    resolve_mcp_tool_listing,
    resolve_pwd_guard,
    resolve_tool_doc_mode,
    resolve_works_at,
)
from kohakuterrarium.core.config.secrets.given import value_of
from kohakuterrarium.core.config.mcp_servers import load_global_mcp_servers
from kohakuterrarium.core.output_wiring import parse_wiring_list
from kohakuterrarium.llm.recovery.outage import outage_fields
from kohakuterrarium.llm.profiles.stated import STATED_KEYS
from kohakuterrarium.modules.tool.doc_mode import validate_doc_mode
from kohakuterrarium.packages.resolve import (
    package_ref,
    resolve_any_path,
    resolve_package_path,
)
from kohakuterrarium.prompt.template import render_template_safe
from kohakuterrarium.utils.deleted import lies_at
from kohakuterrarium.utils.env_interp import (
    interpolate_env_vars as _interpolate_env_vars,
    is_only_default,
    named_env_vars,
    without_env_vars,
)
from kohakuterrarium.utils.file.look import HandedOver
from kohakuterrarium.utils.file.text.toml import tomllib
from kohakuterrarium.utils.limits import current_limits, is_open, require_open
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.tool_names import REMOVED_TOOLS

logger = get_logger(__name__)


def _load_yaml(path: Path) -> dict[str, Any]:
    """Load YAML file."""
    return yaml.safe_load(read_all(path, encoding="utf-8")) or {}


def _load_json(path: Path) -> dict[str, Any]:
    """Load JSON file."""
    return json.loads(read_all(path, encoding="utf-8"))


def _load_toml(path: Path) -> dict[str, Any]:
    """Load TOML file."""
    return tomllib.loads(read_all(path, encoding="utf-8"))


def find_config_file(agent_path: Path) -> Path | None:
    """Find config file in agent folder."""
    for name in CONFIG_NAMES:
        path = agent_path / name
        if path.exists():
            return path
    return None


def _sees_variables(folder: Path) -> bool:
    """Under limits only installed packages do."""
    return current_limits() is None or package_ref(folder) is not None


def expanded(data: dict[str, Any], folder: Path) -> dict[str, Any]:
    """Fill in ``${VAR}`` with what the user gave KT for it, else the environment.

    Model settings that only the default of a variable speaks for are told under
    :data:`FALLBACKS`.
    """
    sees = _sees_variables(folder)
    fallbacks = [
        name
        for name, value in model_settings(data).items()
        if is_only_default(value, value_of if sees else _unknown)
    ]
    filled = _interpolate_env_vars(data, value_of) if sees else without_env_vars(data)
    if fallbacks:
        filled[FALLBACKS] = [*filled.get(FALLBACKS, ()), *fallbacks]
    return filled


def _unknown(name: str) -> None:
    """The value of a variable for a config that may not read any."""


def variables_of(folder: Path, path: Path | None = None) -> list[str]:
    """The ``${VAR}`` without a default that the config in ``folder`` names and gets.

    ``path`` is the file, for a folder with another one than the config of a creature.
    """
    path = path or find_config_file(folder)
    if path is None or not _sees_variables(folder):
        return []
    return named_env_vars(load_config_file(path))


def load_config_file(path: Path) -> dict[str, Any]:
    """Load config file based on extension.

    Raises ConfigError for a file that cannot be parsed or holds no mapping.
    """
    require_open(path)
    suffix = path.suffix.lower()
    readers = {
        ".yaml": _load_yaml,
        ".yml": _load_yaml,
        ".json": _load_json,
        ".toml": _load_toml,
    }
    if suffix not in readers:
        raise ValueError(f"Unsupported config format: {suffix}")
    with told_with(str(path)):
        data = parsed(suffix[1:].upper(), lambda: readers[suffix](path))
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise at_place(str(path), wrong_kind("the file", data, A_MAPPING))
    return data


def _deleted_name(base_config: str, child_dir: Path) -> str:
    """The name of the creature a config means when it was deleted in Studio and can
    still come back, else "" (requires blocking)."""
    clean = base_config.strip("\"'")
    if clean.startswith("@"):
        package, _, rest = clean.partition("/")
        try:
            places = [resolve_package_path(package) / rest]
        except (FileNotFoundError, ValueError):
            places = []
    elif clean.startswith("creatures/"):
        places = [folder / clean for folder in (child_dir, *child_dir.parents)]
    else:
        places = [child_dir / clean]
    deleted = (place for place in places if lies_at(place) != place)
    return next((Path(os.path.normpath(place)).name for place in deleted), "")


def resolve_base_config(base_config: str, child_dir: Path) -> Path | None:
    """
    Resolve base_config path to an actual directory.

    Resolution order:
    1. If starts with '@', resolve as package reference (@package/path)
    2. If starts with 'creatures/', resolve relative to project root
       (walk up from child_dir until we find a directory containing 'creatures/')
    3. Otherwise resolve relative to child config's parent directory
    """
    # YAML may quote the leading @ in package references.
    clean = base_config.strip('"').strip("'")
    if clean.startswith("@"):
        try:
            return resolve_package_path(clean)
        except (FileNotFoundError, ValueError) as e:
            logger.warning(
                "Package reference failed", base_config=base_config, error=str(e)
            )
            return None

    if base_config.startswith("creatures/"):
        search = child_dir
        # Bound malformed lookups even on unusually deep directory trees.
        for _ in range(10):
            candidate = search / base_config
            if candidate.is_dir():
                return candidate
            parent = search.parent
            if parent == search:
                break
            search = parent
        logger.warning(
            "Could not resolve creatures/ path from project root",
            base_config=base_config,
            child_dir=str(child_dir),
        )
        return None

    # Relative to child config's parent directory
    resolved = (child_dir / base_config).resolve()
    if resolved.is_dir():
        return resolved
    logger.warning(
        "Base config directory not found",
        base_config=base_config,
        resolved=str(resolved),
    )
    return None


# The unified merge implementation lives in `core/config/merge.py`.
# It is re-exported above as `_merge_configs` so existing imports keep working.


def _without_removed_tools(tools: list[Any]) -> list[Any]:
    """The entries of ``tools:`` without the built-in ones that KT had once."""

    def is_there(entry: Any) -> bool:
        entry = {"name": entry} if isinstance(entry, str) else entry
        return (
            not isinstance(entry, dict)
            or entry.get("name") not in REMOVED_TOOLS
            or entry.get("type", "builtin") != "builtin"
        )

    return [entry for entry in tools if is_there(entry)]


def _is_of_another_package(ref: str | None, heir: Path) -> bool:
    """Whether ``ref`` is in an installed package and the folder ``heir`` is not in it."""
    if ref is None or ref.startswith("@/"):
        return False
    return ref.split("/")[0] != (package_ref(heir) or "").split("/")[0]


def _load_base_config_data(
    base_path: Path, heirs: tuple[Path, ...] = ()
) -> dict[str, Any] | None:
    """Load raw config data from a base config directory.

    ``heirs`` are the folders that inherit from it, the creature's own first. A
    tool that KT had once is not inherited from another package.
    """
    config_file = find_config_file(base_path)
    if config_file is None:
        logger.warning("No config file in base directory", path=str(base_path))
        return None

    raw = load_config_file(config_file)
    data = with_written_names(expanded(raw, base_path))
    move_former_embedding(data)
    place = str(config_file)
    layers = [(place, dict(data))]
    with told_with(place):
        check_paths(data)
    folders = (*heirs, base_path)
    data = with_found_files(data, folders)

    if "base_config" in data and data["base_config"]:
        grandparent_path = resolve_base_config(data["base_config"], base_path)
        if grandparent_path:
            grandparent_data = _load_base_config_data(grandparent_path, folders)
            if grandparent_data:
                layers += grandparent_data["_layers"]
                with told_with(place):
                    data = _merge_configs(grandparent_data, data)
    data["_layers"] = layers

    prompt_file = data.get("system_prompt_file")
    if prompt_file:
        prompt_path = base_path / prompt_file
        if prompt_path.exists():
            existing_chain = data.get("_prompt_chain", [])
            data["_prompt_chain"] = existing_chain + [str(prompt_path)]

    ancestor_refs = list(data.get("_package_config_refs", []))
    own_ref = package_ref(base_path)
    if heirs and _is_of_another_package(own_ref, heirs[-1]):
        if isinstance(tools := data.get("tools"), list):
            data["tools"] = _without_removed_tools(tools)
    data["_package_config_refs"] = ([own_ref] if own_ref else []) + [
        ref for ref in ancestor_refs if ref != own_ref
    ]
    return data


def _options(data: dict[str, Any], reserved: set[str]) -> dict[str, Any]:
    """The settings of an entry: beside its other keys, which win, or in ``options:``."""
    own = {k: v for k, v in data.items() if k not in reserved}
    nested = own.get("options")
    return (
        {**nested, **{k: v for k, v in own.items() if k != "options"}}
        if isinstance(nested, dict)
        else own
    )


def _parse_input_config(data: dict[str, Any] | None) -> InputConfig:
    """Parse input configuration."""
    if data is None:
        return InputConfig()
    reserved = {"type", "module", "class", "prompt"}
    return InputConfig(
        type=data.get("type", "cli"),
        module=data.get("module"),
        class_name=data.get("class"),
        prompt=data.get("prompt"),
        options=_options(data, reserved),
    )


def _parse_trigger_config(data: dict[str, Any]) -> TriggerConfig:
    """Parse trigger configuration."""
    reserved = {"type", "module", "class", "prompt", "name"}
    return TriggerConfig(
        type=data.get("type", ""),
        module=data.get("module"),
        class_name=data.get("class"),
        prompt=data.get("prompt"),
        name=data.get("name"),
        options=_options(data, reserved),
    )


def _parse_tool_config(data: dict[str, Any]) -> ToolConfigItem:
    """Parse tool configuration.

    ``doc`` stays reserved so old configs carrying it do not break tools.
    """
    reserved = {"name", "type", "module", "class", "doc", "doc_mode"}
    name = data.get("name", "")
    doc_mode = data.get("doc_mode")
    if doc_mode is not None:
        validate_doc_mode(str(doc_mode), where=f"tool {name!r}")
    return ToolConfigItem(
        name=name,
        type=data.get("type", "builtin"),
        module=data.get("module"),
        class_name=data.get("class"),
        options=_options(data, reserved),
        doc_mode=doc_mode,
    )


def _listed(config_data: dict[str, Any], key: str) -> list[Any]:
    """The list under ``key``; a text is a list of that one name."""
    value = config_data.get(key) or []
    return [value] if isinstance(value, str) else list(value)


def _memory_settings(data: Any) -> dict[str, Any]:
    """The ``memory:`` block; ``memory: false`` switches it off."""
    return {"enabled": data} if isinstance(data, bool) else dict(data or {})


def _parse_output_config_item(data: dict[str, Any]) -> OutputConfigItem:
    """Parse a single output configuration item."""
    reserved = {"type", "module", "class"}
    return OutputConfigItem(
        type=data.get("type", "stdout"),
        module=data.get("module"),
        class_name=data.get("class"),
        options=_options(data, reserved),
    )


def _parse_output_config(data: dict[str, Any] | None) -> OutputConfig:
    """Parse output configuration."""
    if data is None:
        return OutputConfig()

    named_outputs = {
        name: _parse_output_config_item(item or {})
        for name, item in (data.get("named_outputs") or {}).items()
    }

    reserved = {"type", "module", "class", "controller_direct", "named_outputs"}
    return OutputConfig(
        type=data.get("type", "stdout"),
        module=data.get("module"),
        class_name=data.get("class"),
        controller_direct=data.get("controller_direct"),
        options=_options(data, reserved),
        named_outputs=named_outputs,
    )


def parse_subagent_config(data: dict[str, Any] | str) -> SubAgentConfigItem:
    """Parse sub-agent configuration."""
    if isinstance(data, str):
        return SubAgentConfigItem(name=data)
    nested = data.get("options")
    if nested is None or isinstance(nested, dict):
        own = {k: v for k, v in data.items() if k != "options"}
        data = {**(nested or {}), **own}
    reserved = {
        "name",
        "type",
        "module",
        "config",
        "description",
        "tools",
        "can_modify",
        "interactive",
    }
    # Preserve extension fields as constructor options for custom sub-agents.
    return SubAgentConfigItem(
        name=data.get("name", ""),
        type=data.get("type", "builtin"),
        module=data.get("module"),
        config_name=data.get("config"),
        description=data.get("description"),
        tools=data.get("tools"),
        can_modify=data.get("can_modify"),
        interactive=data.get("interactive", False),
        options={k: v for k, v in data.items() if k not in reserved},
    )


@HandedOver
def load_agent_config(agent_path: str | Path) -> AgentConfig:
    """Load agent configuration from a folder, a ``@pkg/...`` reference, or a
    config file directly.

    Raises ConfigNotFoundError for a missing path, PackageError for a bad
    ``@pkg`` reference, ConfigError for an invalid config.
    """
    agent_path = resolve_any_path(agent_path)

    if not agent_path.exists():
        raise ConfigNotFoundError(f"Agent path not found: {agent_path}")

    # Accept either a folder or a direct config file. When the user
    # points at the file itself, treat its parent as the agent folder
    # so relative references inside the config still resolve correctly.
    if agent_path.is_file():
        config_file = agent_path
        agent_path = agent_path.parent
    else:
        config_file = find_config_file(agent_path)
        if config_file is None:
            raise ConfigNotFoundError(f"No config file found in: {agent_path}")

    logger.debug("Loading config", path=str(config_file))
    raw_config = load_config_file(config_file)

    config_data = expanded(raw_config, agent_path)

    return build_agent_config(config_data, agent_path, place=str(config_file))


def _package_config_refs(config_data: dict[str, Any], agent_path: Path) -> list[str]:
    """Return this creature's package ref, then each packaged ancestor."""
    own_ref = package_ref(agent_path)
    ancestor_refs = [
        ref
        for ref in config_data.get("_package_config_refs", [])
        if isinstance(ref, str) and ref and ref != own_ref
    ]
    return ([own_ref] if own_ref else []) + ancestor_refs


def _resolve_inheritance(
    config_data: dict[str, Any], agent_path: Path
) -> dict[str, Any]:
    """Recursively merge any declared ``base_config`` into the child config.

    Sets ``_base_path`` when inheritance resolved. Raises ConfigNotFoundError
    rather than degrading: an agent missing its base runs and behaves wrongly
    with no visible cause.
    """
    check_paths(config_data)
    base_config_ref = config_data.get("base_config")
    if not base_config_ref:
        return config_data

    base_path = resolve_base_config(base_config_ref, agent_path)
    if not base_path and base_config_ref.startswith("@"):
        try:
            base_path = resolve_package_path(base_config_ref)
        except PackageNotInstalledError as error:
            raise ConfigNotFoundError(str(error)) from error
        except (FileNotFoundError, ValueError):
            pass
    if not base_path:
        if name := _deleted_name(base_config_ref, agent_path):
            heir = agent_path.name
            if any(agent_path.glob("terrarium.y*ml")):
                raise ConfigNotFoundError(
                    f'The team "{heir}" lacks "{name}", which was deleted in Studio. '
                    "Press Restore under Recently deleted in Studio, or take it out "
                    "of the team."
                )
            raise ConfigNotFoundError(
                f'"{heir}" is built on "{name}", which was deleted in Studio. '
                "Press Restore under Recently deleted in Studio, or build it on "
                "another creature."
            )
        raise ConfigNotFoundError(
            f"base_config {base_config_ref!r} could not be resolved "
            f"(from {agent_path}). Install the missing package or fix "
            "the path."
        )

    base_data = _load_base_config_data(base_path, (agent_path,))
    if not base_data:
        return config_data

    logger.debug(
        "Merging base config",
        base=str(base_path),
        child=str(agent_path),
    )
    ancestor_refs = list(base_data.get("_package_config_refs", []))
    merged = _merge_configs(base_data, config_data)
    merged["_base_path"] = base_path
    merged["_package_config_refs"] = ancestor_refs
    return merged


def _model_overrides(data: dict[str, Any], field: str) -> dict[str, str]:
    models = data.get(field)
    if models is None:
        return {}
    if not isinstance(models, dict):
        raise ConfigError(f"{field} must be a mapping")
    result = {}
    for key, value in models.items():
        if not isinstance(key, str) or not key.strip():
            raise ConfigError(f"Invalid key in {field}: {key!r}")
        key = key.strip()
        if key in result:
            raise ConfigError(f"Duplicate key in {field}: {key!r}")
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(
                f"Expected a non-empty model selector for {field}[{key!r}]"
            )
        result[key] = value.strip()
    return result


def _outage(value: Any) -> dict[str, Any] | bool | None:
    """The ``outage`` setting as written, once it is known to mean something."""
    outage_fields(value)
    return value


def _spawn_config(data: dict[str, Any]) -> SpawnConfig:
    """The ``spawn:`` block, see :class:`SpawnConfig`."""
    raw = data.get("spawn")
    if raw is None:
        return SpawnConfig()
    if not isinstance(raw, dict):
        raise ConfigError("spawn must be a mapping")
    unknown = sorted(set(raw) - {"first", "ratio", "limit"})
    if unknown:
        raise ConfigError(f"Unknown key in spawn: {', '.join(map(str, unknown))}")
    return SpawnConfig(**{key: check_spawn_value(key, raw[key]) for key in raw})


def check_spawn_value(key: str, value: Any) -> int | float | str | None:
    """``value`` when a :class:`SpawnConfig` field may hold it, else ConfigError."""
    if value is None:
        return None
    if key == "ratio":
        wanted, valid = "a number from 0 to 1", type(value) in (int, float)
        valid = valid and 0 <= value <= 1
    else:
        wanted = f"a whole number from 0 or {UNLIMITED!r}"
        valid = value == UNLIMITED or (type(value) is int and value >= 0)
        valid = valid and key in ("first", "limit")
    if not valid:
        raise ConfigError(f"spawn.{key} must be {wanted}, got {value!r}")
    return value


def _fallback_settings(
    config_data: dict[str, Any], controller_data: dict[str, Any]
) -> list[str]:
    """The model settings of the config that only the default of a variable speaks for."""
    marked = config_data.get(FALLBACKS, ())
    return [
        key
        for key in sorted(STATED_KEYS)
        if (f"controller.{key}" if key in controller_data else key) in marked
    ]


def _construct_agent_config(
    config_data: dict[str, Any], agent_path: Path
) -> AgentConfig:
    """Build the AgentConfig dataclass from a (possibly merged) config dict.

    ``config_data`` has passed :func:`check_creature`.
    """
    controller_data = config_data.get("controller") or {}
    wiring = config_data.get("output_wiring")
    budget = config_data.get("skill_index_budget_bytes")
    max_messages = controller_data.get("max_messages", config_data.get("max_messages"))

    return AgentConfig(
        name=config_data.get("name", agent_path.name),
        subagent_models=_model_overrides(config_data, "subagent_models"),
        child_models=_model_overrides(config_data, "child_models"),
        spawn=_spawn_config(config_data),
        attention=by_name(config_data.get("attention")),
        version=config_data.get("version", "1.0"),
        look=config_data.get("look") or "",
        # ``llm:`` is the canonical YAML key; ``llm_profile:`` (the
        # dataclass field name) is accepted as an alias so writing the
        # field name in YAML is no longer silently dropped.
        llm_profile=controller_data.get(
            "llm",
            controller_data.get(
                "llm_profile",
                config_data.get("llm", config_data.get("llm_profile", "")),
            ),
        ),
        model=controller_data.get("model", config_data.get("model", "")),
        provider=controller_data.get("provider", config_data.get("provider", "")),
        variation_selections={
            str(group): str(option)
            for group, option in (
                controller_data.get(
                    "variation_selections", config_data.get("variation_selections", {})
                )
                or {}
            ).items()
        },
        variation=controller_data.get("variation", config_data.get("variation", "")),
        auth_mode=controller_data.get("auth_mode", config_data.get("auth_mode", "")),
        api_key_env=controller_data.get(
            "api_key_env", config_data.get("api_key_env", "")
        ),
        key_name=str(
            controller_data.get("key_name", config_data.get("key_name")) or ""
        ),
        base_url=controller_data.get("base_url", config_data.get("base_url", "")),
        temperature=controller_data.get("temperature", config_data.get("temperature")),
        max_tokens=controller_data.get(
            "max_tokens", config_data.get("max_tokens", None)
        ),
        reasoning_effort=controller_data.get(
            "reasoning_effort", config_data.get("reasoning_effort")
        ),
        service_tier=controller_data.get(
            "service_tier", config_data.get("service_tier", None)
        ),
        extra_body=controller_data.get("extra_body", config_data.get("extra_body", {})),
        retry_policy=controller_data.get(
            "retry_policy", config_data.get("retry_policy")
        ),
        fallback_settings=_fallback_settings(config_data, controller_data),
        outage=_outage(controller_data.get("outage", config_data.get("outage"))),
        system_prompt=(
            "You are a helpful assistant."
            if config_data.get("system_prompt") is None
            else config_data["system_prompt"]
        ),
        system_prompt_file=config_data.get("system_prompt_file"),
        prompt_context_files=config_data.get("prompt_context_files") or {},
        tool_doc_mode=resolve_tool_doc_mode(controller_data, config_data),
        background_jobs=bool(
            controller_data.get(
                "background_jobs", config_data.get("background_jobs", True)
            )
        ),
        mcp_tool_listing=resolve_mcp_tool_listing(controller_data, config_data),
        include_tools_in_prompt=controller_data.get(
            "include_tools_in_prompt", config_data.get("include_tools_in_prompt", True)
        ),
        include_hints_in_prompt=controller_data.get(
            "include_hints_in_prompt", config_data.get("include_hints_in_prompt", True)
        ),
        # Same two-scope rule as every other controller key: the
        # ``controller:`` block wins, top-level is the fallback.
        # (These three used to be controller-scope only — top-level
        # values were silently ignored.)
        max_messages=0 if max_messages is None else max_messages,
        ephemeral=controller_data.get("ephemeral", config_data.get("ephemeral", False)),
        pwd_guard=resolve_pwd_guard(controller_data, config_data),
        works_at=resolve_works_at(config_data),
        package_tools_here=config_data.get("package_tools_here") is True,
        tool_format=controller_data.get(
            "tool_format", config_data.get("tool_format", "native")
        ),
        input=_parse_input_config(config_data.get("input")),
        triggers=[_parse_trigger_config(t) for t in config_data.get("triggers") or []],
        tools=[_parse_tool_config(t) for t in config_data.get("tools") or []],
        subagents=[parse_subagent_config(s) for s in _listed(config_data, "subagents")],
        fork_enabled=config_data.get("fork_enabled", True),
        project_subagents=config_data.get("project_subagents", True),
        output=_parse_output_config(config_data.get("output")),
        compact=config_data.get("compact"),
        startup_trigger=config_data.get("startup_trigger"),
        termination=config_data.get("termination"),
        max_iterations=config_data.get("max_iterations"),
        default_plugins=_listed(config_data, "default_plugins"),
        agent_path=agent_path,
        session_key=config_data.get("session_key"),
        mcp_servers=_listed(config_data, "mcp_servers"),
        mcp_registry=config_data.get("_mcp_registry"),
        plugins=_listed(config_data, "plugins"),
        memory=_memory_settings(config_data.get("memory")),
        history=dict(config_data.get("history") or {}),
        output_wiring=parse_wiring_list(wiring),
        skills=_listed(config_data, "skills"),
        disable_provider_tools=_listed(config_data, "disable_provider_tools"),
        skill_index_budget_bytes=4096 if budget is None else int(budget),
        framework_hint_overrides=dict(
            config_data.get("framework_hint_overrides")
            or config_data.get("framework_hints")
            or {}
        ),
    )


def _text_of(path: Path, key: str) -> str:
    """The text of the file that ``key`` names."""
    if path.is_dir():
        raise ConfigError(f"`{key}` names a folder, not a file: {path}")
    try:
        return read_all(path, encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ConfigError(
            f"`{key}` names a file that is not saved as UTF-8: {path}"
        ) from exc


def _check_prompt(prompt: Any) -> None:
    if not isinstance(prompt, str):
        raise ConfigError(wrong_kind("system_prompt", prompt, A_TEXT))


def _check_numbers(config: AgentConfig) -> None:
    """Raise ConfigError for a limit that is no number."""
    if not is_number(config.max_messages):
        raise ConfigError(wrong_kind("max_messages", config.max_messages, A_NUMBER))
    if config.max_iterations and not is_number(config.max_iterations):
        raise ConfigError(wrong_kind("max_iterations", config.max_iterations, A_NUMBER))


def _load_prompt_chain(config: AgentConfig, config_data: dict[str, Any]) -> None:
    """Load system prompt from the file chain (base prompts + child prompt).

    Mutates config.system_prompt in place.  Sources are combined in order:

    1. File-based prompts from the inheritance chain (``_prompt_chain``)
    2. The child's own ``system_prompt_file`` (if not already in chain)
    3. An inline ``system_prompt`` set by the child config
       (tracked as ``_inline_system_prompt`` during merge)

    All present sources are joined with double newlines.
    """
    base_path = config_data.get("_base_path")
    prompt_chain: list[str] = config_data.get("_prompt_chain", [])
    inline_prompt: str | None = config_data.get("_inline_system_prompt")
    prompt_parts: list[str] = []

    for chain_path in prompt_chain:
        chain_file = Path(chain_path)
        if chain_file.exists():
            require_open(chain_file)
            prompt_parts.append(_text_of(chain_file, "system_prompt_file"))
            logger.debug("Loaded chain prompt", path=str(chain_file))

    if config.system_prompt_file and config.agent_path:
        prompt_path = config.agent_path / config.system_prompt_file
        if not prompt_path.exists() and base_path:
            prompt_path = base_path / config.system_prompt_file
        if prompt_path.exists():
            # A child's inherited file may already be recorded in the chain.
            resolved = str(prompt_path.resolve())
            chain_resolved = [str(Path(p).resolve()) for p in prompt_chain]
            if resolved not in chain_resolved:
                require_open(prompt_path)
                prompt_parts.append(_text_of(prompt_path, "system_prompt_file"))
                logger.debug("Loaded child prompt", path=str(prompt_path))

    if inline_prompt:
        _check_prompt(inline_prompt)
        prompt_parts.append(inline_prompt)
        logger.debug("Appended inline system_prompt to chain")

    if prompt_parts:
        config.system_prompt = "\n\n".join(prompt_parts)
        logger.debug(
            "Assembled system prompt from chain",
            parts=len(prompt_parts),
        )


def _render_prompt_context(config: AgentConfig) -> None:
    """Load prompt context files and render Jinja template variables.

    Mutates config.system_prompt in place if context files are found.
    """
    if not config.prompt_context_files or not config.agent_path:
        return

    context_vars: dict[str, str] = {}
    for var_name, file_path in config.prompt_context_files.items():
        full_path = config.agent_path / file_path
        if full_path.exists() and is_open(full_path):
            key = f"prompt_context_files.{var_name}"
            context_vars[var_name] = _text_of(full_path, key)
            logger.debug(
                "Loaded prompt context file",
                variable=var_name,
                path=str(full_path),
            )
        else:
            logger.warning(
                "Prompt context file not found",
                variable=var_name,
                path=str(full_path),
            )

    if context_vars:
        config.system_prompt = render_template_safe(
            config.system_prompt, **context_vars
        )
        logger.debug(
            "Rendered system prompt with context",
            variables=list(context_vars.keys()),
        )


def _merge_global_mcp_servers(config_data: dict[str, Any]) -> dict[str, Any]:
    """Add the servers for every creature to those of a creature's config.

    One of the same name in the config goes before; a missing or malformed global file
    degrades silently.
    """
    shared = load_global_mcp_servers()
    config_data["_mcp_registry"] = shared
    if shared:
        own = config_data.get("mcp_servers") or []
        config_data["mcp_servers"] = with_shared_servers(shared, own)
    return config_data


def _notes(
    layers: list[tuple[str, dict[str, Any]]], merged: dict[str, Any]
) -> list[str]:
    """What the files of a config say without effect, each with its file."""
    described = [*merged["_mcp_registry"], *(merged.get("mcp_servers") or ())]
    servers = [
        one.get("name")
        for one in described
        if isinstance(one, dict) and not is_switch(one)
    ]
    return [
        f"{place}: {note}" if place else note
        for place, data in layers
        for note in creature_notes(data, servers)
    ]


def _missing_prompt(
    place: str, own: dict[str, Any], folder: Path, merged: dict[str, Any]
) -> list[str]:
    """The note that the prompt file which a config names itself is not there."""
    named = own.get("system_prompt_file")
    folders = filter(None, (folder, merged.get("_base_path")))
    if not named or any((Path(one) / named).exists() for one in folders):
        return []
    note = f"`system_prompt_file` names {named}, which is not there"
    return [f"{place}: {note}" if place else note]


@HandedOver
def build_agent_config(
    config_data: dict[str, Any],
    agent_path: Path | None = None,
    *,
    place: str = "",
) -> AgentConfig:
    """Build an AgentConfig from a raw config dict.

    Handles inheritance, system-prompt loading, and template rendering. With no
    ``agent_path`` relative references resolve against the process cwd. ``place``
    says where the config is written; a ConfigError begins with it.
    """
    with told_with(place):
        return _build_agent_config(config_data, agent_path, place)


def _build_agent_config(
    config_data: dict[str, Any], agent_path: Path | None, place: str
) -> AgentConfig:
    if not isinstance(config_data, dict):
        raise ConfigError(wrong_kind("the config", config_data, A_MAPPING))
    if agent_path is None:
        config_data = dict(config_data)
        config_data.setdefault("name", "agent")
        agent_path = Path.cwd()
    config_data = with_written_names(expanded(config_data, agent_path))
    move_former_embedding(config_data)
    own_layer = (place, dict(config_data))
    config_data = _resolve_inheritance(config_data, agent_path)
    layers = [own_layer, *config_data.get("_layers", [])]
    check_creature(config_data, layers)
    config_data = _merge_global_mcp_servers(config_data)
    package_config_refs = _package_config_refs(config_data, agent_path)
    if place and len(layers) > 1:
        bases = ", ".join(file for file, _data in layers[1:])
        place = f"{place} (builds on {bases})"
    with told_with(place):
        config = _construct_agent_config(config_data, agent_path)
        config.package_config_refs = package_config_refs
        config.config_place = place
        config.notes = _notes(layers, config_data)
        config.notes += _missing_prompt(*own_layer, agent_path, config_data)
        _load_prompt_chain(config, config_data)
        _check_prompt(config.system_prompt)
        _check_numbers(config)
        _render_prompt_context(config)

    logger.info("Agent config loaded", agent_name=config.name, model=config.model)
    return config
