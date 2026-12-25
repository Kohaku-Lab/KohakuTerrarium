"""The config of a creature in a copy for somebody else (blocking).

What everybody on the server has stays named: installed packages and the server's own
project. The giver's own folder is not: the copy has the prompt and the settings, and
no part whose code lies there. A key that the giver's session keeps does not come along.
"""

from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.secrets.marks import mark, read_mark
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.packages.installed.at_fault import package_at
from kohakuterrarium.packages.resolve import package_ref, resolve_package_path
from kohakuterrarium.utils.env_interp import without_env_vars
from kohakuterrarium.utils.limits import runs_code
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

Config = dict[str, Any]

_PART_LISTS = ("tools", "subagents", "triggers", "plugins")
_MODEL = ("llm_profile", "llm_is_picked", "model", "provider", "variation_selections")
# What a creature that runs no code may say of itself: texts, numbers and switches.
_HARMLESS = (
    "name version look system_prompt tool_doc_mode background_jobs "
    "include_tools_in_prompt include_hints_in_prompt max_messages ephemeral "
    "sanitize_orphan_tool_calls fork_enabled disable_provider_tools max_iterations "
    "framework_hint_overrides variation temperature max_tokens reasoning_effort "
    "service_tier subagents_stated_only knobs_stated_only"
).split()


def folder_for_all(config: Config, *refs: Any) -> tuple[str, str] | None:
    """``(reference, folder)`` of the creature when everybody on the server has it."""
    folder = config.get("agent_path")
    if isinstance(folder, str) and folder and (ref := package_ref(Path(folder))):
        return ref, folder
    for ref in refs:
        if not isinstance(ref, str) or not ref.startswith("@"):
            continue
        try:
            found = resolve_package_path(ref)
        except (FileNotFoundError, ValueError):
            continue
        if found.exists():
            return ref, str(found)
    return None


def config_for_others(
    config: Config, *refs: Any, runs_code_here: bool = True
) -> tuple[Config, str | None, list[str]]:
    """``(config, reference, parts left behind)`` of a creature in a copy.

    ``refs`` are further places the creature may come from. Without ``runs_code_here``
    the config is that of the installed package, else only what runs no code.
    """
    shared = folder_for_all(config, *refs)
    if not runs_code_here:
        made, left = _harmless(config, shared)
        return made, shared and shared[0], left
    config, left = without_key_names(config), []
    if shared is not None:
        return {**config, "agent_path": shared[1]}, shared[0], left
    config |= {"agent_path": None, "config_place": "", "prompt_context_files": {}}
    for name in _PART_LISTS:
        parts = config.get(name)
        if isinstance(parts, list):
            config[name] = [one for one in parts if not _is_own_code(one)]
            left += [_name_of(one) for one in parts if _is_own_code(one)]
    for name in ("input", "output"):
        if _is_own_code(config.get(name)):
            left.append(name)
            config[name] = pack_agent_config(AgentConfig(name="x"))[name]
    return config, None, left


def without_key_names(value: Any) -> Any:
    """``value`` with marks that no longer say under which name a key is stored."""
    if isinstance(value, dict):
        return {key: without_key_names(one) for key, one in value.items()}
    if isinstance(value, (list, tuple)):
        return [without_key_names(one) for one in value]
    marked = read_mark(value)
    return mark(marked[0]) if marked and marked[1] else value


def _is_own_code(part: Any) -> bool:
    """Whether the code of ``part`` is a file that belongs to no installed package."""
    if not isinstance(part, dict) or part.get("type") != "custom":
        return False
    module = part.get("module")
    if not module:
        return False
    return not Path(module).is_absolute() or not package_at(Path(module))


def _name_of(part: Config) -> str:
    return str(part.get("name") or part.get("class_name") or part.get("type"))


def _harmless(
    config: Config, shared: tuple[str, str] | None
) -> tuple[Config, list[str]]:
    model = {key: config[key] for key in _MODEL if key in config}
    if shared is not None:
        try:
            installed = pack_agent_config(load_agent_config(shared[1]))
            named = str(config.get("name") or installed["name"])
            return without_env_vars({**installed, **model, "name": named}), []
        except Exception as exc:
            logger.warning("Installed config not read", ref=shared[0], error=str(exc))
    made = pack_agent_config(AgentConfig(name=str(config.get("name") or "creature")))
    made |= {key: config[key] for key in _HARMLESS if key in config} | model
    left: list[str] = []
    made["tools"] = []
    for tool in config.get("tools") or ():
        name = tool.get("name") if isinstance(tool, dict) else None
        if _is_harmless_tool(tool):
            plain = {"name": name, "type": "builtin"}
            made["tools"].append(plain | {"doc_mode": tool.get("doc_mode")})
        elif name:
            left.append(str(name))
    made["subagents"] = [
        {"name": one["name"], "type": "builtin"}
        for one in config.get("subagents") or ()
        if isinstance(one, dict) and one.get("type", "builtin") == "builtin"
        if isinstance(one.get("name"), str)
    ]
    return without_env_vars(made), left


def _is_harmless_tool(entry: Any) -> bool:
    if not isinstance(entry, dict) or entry.get("type", "builtin") != "builtin":
        return False
    name = entry.get("name")
    tool = get_builtin_tool(name) if isinstance(name, str) else None
    return tool is not None and not runs_code(tool)


__all__ = ["config_for_others", "folder_for_all", "without_key_names"]
