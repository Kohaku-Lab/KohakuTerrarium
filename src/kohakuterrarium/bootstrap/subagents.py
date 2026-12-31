"""
Resolve and register configured sub-agents.
"""

import copy
import difflib
from dataclasses import fields, replace
from pathlib import Path
from typing import Any

from kohakuterrarium.bootstrap.problems import config_note, config_problem
from kohakuterrarium.bootstrap.tools import module_origin
from kohakuterrarium.bootstrap.unknown import no_package_subagent
from kohakuterrarium.builtins.subagent_catalog import get_builtin_subagent_config
from kohakuterrarium.core.config.files import config_folders
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.config.origin import package_of_entry
from kohakuterrarium.core.loader import CodeLeftOutError, ModuleLoader, ModuleLoadError
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.modules.subagent import SubAgentManager
from kohakuterrarium.modules.subagent.config import (
    SubAgentConfig,
    interactive_ignored,
    output_to_ignored,
    return_as_context_ignored,
)
from kohakuterrarium.modules.tool.origin import ToolOrigin
from kohakuterrarium.packages.installed.at_fault import of_package
from kohakuterrarium.packages.resolve import resolve_package_subagent
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.config_values import A_NAME, is_name, wrong_list

logger = get_logger(__name__)


_SETTINGS = {f.name: f for f in fields(SubAgentConfig) if f.name != "name"}
# Accepted by SubAgentConfig, read by nothing.
_ACCEPTED_ONLY = {
    "interactive",
    "context_mode",
    "output_to",
    "output_module",
    "return_as_context",
}


def _given(item: Any) -> dict[str, Any]:
    """The entry's settings as SubAgentConfig fields, without the empty ones.

    An empty value counts only where None is the field's own default, as in
    ``model``.
    """
    stated = {
        "description": item.description,
        "tools": item.tools,
        "can_modify": item.can_modify,
    }
    stated |= {key: v for key, v in item.options.items() if key in _SETTINGS}
    given = {
        key: value
        for key, value in stated.items()
        if value not in (None, "") or _SETTINGS[key].default is None
    }
    if isinstance(given.get("modifying_tools"), list):
        given["modifying_tools"] = set(given["modifying_tools"])
    return copy.deepcopy(given)


def _with_entry(config: SubAgentConfig, item: Any) -> SubAgentConfig:
    """A copy of a preset or module config with the entry's settings in it."""
    config = copy.deepcopy(config)
    given = _given(item)
    tools = given.get("tools")
    if tools is not None and not (
        isinstance(tools, (list, str, dict)) and all(map(is_name, tools))
    ):
        example = f"- {{name: {item.name}, tools: [read, grep]}}"
        wanted = "a list of tool names"
        key = f"subagents: {item.name}: tools"
        wrong = wrong_list(key, tools, wanted, example, A_NAME)
        raise ConfigError(wrong)
    if given.get("prompt_file"):
        config.system_prompt = ""
    for key, value in given.items():
        setattr(config, key, value)
    return config


def _with_found_prompts(
    config: SubAgentConfig, item: Any, loader: ModuleLoader
) -> SubAgentConfig:
    """``config`` with the prompt files that only the folders of its module have."""
    own = loader.agent_path
    named = {
        key: name
        for key in ("prompt_file", "extra_prompt_file")
        if (name := getattr(config, key, None)) and not (own and (own / name).is_file())
    }
    file = loader.module_file(item.module, item.type) if named else None
    if file is None:
        return config
    config = copy.copy(config)
    folders = config_folders(file)
    for key, name in named.items():
        found = next((f / name for f in folders if (f / name).is_file()), None)
        if found is not None:
            setattr(config, key, str(found.resolve()))
    return config


def _note_missing_prompts(config: SubAgentConfig, loader: ModuleLoader | None) -> None:
    """Note each prompt file of a sub-agent that is not there."""
    folder = loader.agent_path if loader is not None else None
    if folder is None:
        return
    keys = ["extra_prompt_file"] + ([] if config.system_prompt else ["prompt_file"])
    for key in keys:
        file = getattr(config, key)
        if file and not (folder / file).is_file():
            config_note(
                f"Sub-agent {config.name!r} sets `{key}` to {file}, which is not "
                "there; it runs without that text",
                subagent_name=config.name,
            )


def _note_empty_memory(creature: AgentConfig, former: str) -> None:
    """Note a memory folder of ``creature`` without files, when its ``former`` one has some."""
    named, folder = creature.memory.get("path"), creature.agent_path
    if not named or folder is None:
        return
    now, before = folder / str(named), folder / former
    if _has_files(before) and not _has_files(now):
        config_note(
            f"`memory.path` is {now}, which has no files; what is in {before} is not "
            "read. Move those files there, or remove `path`",
            first=True,
        )


def _has_files(folder: Path) -> bool:
    return any(path.is_file() for path in folder.rglob("*"))


def unused_settings(item: Any) -> list[str]:
    """One sentence for each key of a sub-agent entry that changes nothing."""
    name, options = item.name, item.options
    notes = []
    if item.interactive:
        notes.append(interactive_ignored(name))
    if any(options.get(key) is not None for key in ("output_to", "output_module")):
        notes.append(output_to_ignored(name))
    if options.get("return_as_context"):
        notes.append(return_as_context_ignored(name))

    def note(key: str, why: str) -> None:
        notes.append(f"Sub-agent {name!r} sets `{key}`, which {why}.")

    if options.get("context_mode") is not None and not item.interactive:
        note("context_mode", "has no effect")
    if options.get("temperature") is not None:
        note("temperature", "has no effect: set it on the model it uses")
    if options.get("stateless") is False:
        note("stateless", "has no effect: every run starts afresh")
    if options.get("modifying_tools") is not None:
        note("modifying_tools", "has no effect")
    if options.get("system_prompt") and options.get("prompt_file"):
        note("prompt_file", "has no effect beside `system_prompt`")
    for key, value, other in (
        ("module", item.module, item.config_name),
        ("config", item.config_name, item.module),
    ):
        if key == "module" and item.type == "package":
            continue
        if value and item.type == "builtin":
            note(key, "has no effect on a built-in one: add `type: custom` for it")
        elif value and not other:
            missing = "config" if key == "module" else "module"
            note(key, f"has no effect without `{missing}`")
    for key, value in options.items():
        if value is None or key in _SETTINGS or key in _ACCEPTED_ONLY:
            continue
        meant = _meant(str(key))
        hint = f"; did you mean `{meant}`?" if meant else "."
        notes.append(
            f"Sub-agent {name!r} sets `{key}`, which KT does not know and does not "
            f"use{hint}"
        )
    return notes


def _meant(key: str) -> str:
    """The setting an unknown key was probably meant to be, or ``""``."""
    if key == "prompt":
        return "system_prompt"
    close = difflib.get_close_matches(key, _SETTINGS, n=1, cutoff=0.75)
    return close[0] if close else ""


def _own_definition(item: Any) -> str:
    """The fields with which an entry describes a sub-agent of its own."""
    fields = [
        key
        for key in ("prompt", "system_prompt", "prompt_file")
        if item.options.get(key)
    ]
    fields += [key for key in ("module", "tools") if getattr(item, key)]
    return ", ".join(f"`{key}`" for key in fields)


def unavailable_builtin(item: Any, creature: AgentConfig | None = None) -> str:
    """One sentence when an entry names a built-in sub-agent that KT does not have.

    It names the package whose part of the config of ``creature`` has the entry.
    """
    if item.type != "builtin" or _own_definition(item):
        return ""
    if get_builtin_subagent_config(item.name) is not None:
        return ""
    package = package_of_entry(creature, "subagents", item.name) if creature else ""
    remedy = "" if package else "Remove this entry; "
    use = "use" if remedy else "Use"
    return (
        f"Skipping unavailable builtin sub-agent {item.name!r}{of_package(package)}. "
        f"The remaining configuration will still load. {remedy}{use} "
        "explore/critic for bounded inspection "
        "and graph creatures for substantial delegated work."
    )


def create_subagent_config(
    item: Any,
    loader: ModuleLoader | None,
    *,
    strict: bool = False,
    creature: AgentConfig | None = None,
) -> SubAgentConfig | None:
    """Resolve a builtin, module-backed, or inline sub-agent config of ``creature``.

    An entry that cannot be used raises :class:`ConfigError` in strict mode and
    is None otherwise. The bare name of an unknown builtin is None in both.
    """
    for note in unused_settings(item):
        config_note(note, subagent_name=item.name)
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
                note = unavailable_builtin(item, creature)
                config_note(note, subagent_name=item.name)
                return None

            folder = creature.memory.get("path") if creature else None
            if folder and config.memory_path:
                config = replace(config, memory_path=str(folder))
            return _with_entry(config, item)

        case "custom" | "package":
            listed = item.type == "package" and not item.module
            if listed and not _own_definition(item):
                found = resolve_package_subagent(item.name)
                if found is None:
                    config_problem(
                        strict, no_package_subagent(item.name), subagent_name=item.name
                    )
                    return None
                item = replace(item, module=found[0], config_name=found[1])
            # Module-backed entries use their config object as the base.
            if item.module and (item.config_name or item.type == "package"):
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
                        kind=SubAgentConfig,
                        named=item.name,
                    )
                    config = _with_found_prompts(config, item, loader)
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
                return _with_entry(config, item)

            # A custom entry without a module is a self-contained YAML config.
            unknown = {
                key: value
                for key, value in item.options.items()
                if key not in _SETTINGS and key not in _ACCEPTED_ONLY
            }
            config_dict = {
                "description": f"{item.name} sub-agent",
                **unknown,
                **_given(item),
            }
            return SubAgentConfig.from_dict({"name": item.name, **config_dict})

        case _:
            config_problem(
                strict,
                f"Unknown type {item.type!r} for sub-agent {item.name!r}",
                subagent_name=item.name,
            )
            return None


def _origin(item: Any, config: AgentConfig) -> ToolOrigin:
    module = item.module or ""
    if item.type == "package" and not module:
        found = resolve_package_subagent(item.name)
        module = found[0] if found else ""
    return module_origin(item.type, module, config)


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
        subagent_manager.register(fork, asked_for=False)
    remembering = [
        builtin.memory_path
        for item in config.subagents
        if item.type == "builtin" and not item.options.get("memory_path")
        if (builtin := get_builtin_subagent_config(item.name)) and builtin.memory_path
    ]
    if remembering:
        _note_empty_memory(config, remembering[0])
    for subagent_item in config.subagents:
        if subagent_item.name == "fork" and not config.fork_enabled:
            continue
        sa_config = create_subagent_config(
            subagent_item, loader, strict=strict, creature=config
        )
        if sa_config:
            _note_missing_prompts(sa_config, loader)
            subagent_manager.register(sa_config, origin=_origin(subagent_item, config))

    if subagent_manager.list_subagents():
        logger.info(
            "Sub-agents registered",
            subagents=subagent_manager.list_subagents(),
        )
