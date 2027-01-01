"""What a creature is built from, looked up in a thread before it is built.

The building itself runs on the event loop. Within :func:`looked_ahead` it finds the
modules imported and most of the files it asks for read. What cannot be found ahead is left
to the building, which tells of it.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.bootstrap.llm import config_names_llm
from kohakuterrarium.bootstrap.packaged import from_package
from kohakuterrarium.bootstrap.tools import is_removed
from kohakuterrarium.builtin_skills import read_own_docs
from kohakuterrarium.builtins.plugin_catalog import (
    list_catalog_plugins,
    resolve_plugin_specs,
)
from kohakuterrarium.builtins.subagent_catalog import get_builtin_subagent_config
from kohakuterrarium.builtins.tool_catalog import is_builtin_tool
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.core.memory.model import TOOL_NAME
from kohakuterrarium.external.binding import bound_creature_class, selected_profile
from kohakuterrarium.llm.create import import_provider
from kohakuterrarium.packages.manifest import package_hints_for
from kohakuterrarium.packages.resolve import (
    ensure_package_importable,
    resolve_package_subagent,
    resolve_package_tool,
    resolve_package_trigger,
)
from kohakuterrarium.packages.slots.slots import iter_package_user_command_entries
from kohakuterrarium.packages.walk import is_gone, list_packages, package_snapshot
from kohakuterrarium.packages.words import said_by_package
from kohakuterrarium.skills import discover_skills
from kohakuterrarium.skills.settings import resolve_skill_roots
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.file.look import Look, one_look, resolved
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_given = deferred_module("kohakuterrarium.core.given.part")
_browser = deferred_module("kohakuterrarium.browser.program.here")
_render = deferred("kohakuterrarium.prompt.template:render_template")
_choosing_keys = deferred_module("kohakuterrarium.llm.keys.choosing")
load_settings = deferred("kohakuterrarium.computer.settings:load_settings")
list_builtin_user_commands = deferred(
    "kohakuterrarium.builtins.user_commands:list_builtin_user_commands"
)

# Tools that a creature has without listing them.
_ALWAYS = (TOOL_NAME, "skill", "info")


@asynccontextmanager
async def looked_ahead(
    config_of: Callable[[], AgentConfig] | None,
    *,
    model: Any = None,
    fallback: str | None = None,
    pwd: str | Path | None = None,
) -> AsyncIterator[None]:
    """Build a creature in this block, in one step of the loop.

    ``config_of`` gives its config (blocking); without one only what every creature has
    is looked up. ``model`` is given to it, ``fallback`` only where its config names none.
    """
    with one_look(Look()):
        await asyncio.to_thread(_look, config_of, model, fallback, pwd)
        yield


def _look(
    config_of: Callable[[], AgentConfig] | None,
    model: Any,
    fallback: str | None,
    pwd: Any,
) -> None:
    with package_snapshot():
        config = None
        if config_of is not None and (config := _tried(config_of)) is None:
            return
        _tried(lambda: _browser.PROGRAM.can_be_here())
        _tried(lambda: _browser.PROGRAM.uses())
        _tried(load_settings)
        _tried(lambda: _render(""))
        _tried(lambda: _given.converter.converts())
        _tried(read_own_docs)
        _tried(list_builtin_user_commands)
        for name in _ALWAYS:
            _tried(partial(is_builtin_tool, name))
        loader = ModuleLoader()
        _tried(partial(_import_plugins, loader, config))
        _tried(partial(_import_commands, loader))
        if config is None:
            return
        _import_parts(loader, config)
        if model is None and not config_names_llm(config):
            model = fallback
        _tried(partial(_import_model, config, model))
        _tried(partial(package_hints_for, config.agent_path))
        _tried(partial(_find_skills, config, pwd))


def _tried(find: Callable[[], Any]) -> Any:
    """What ``find`` gives, or None where it fails."""
    try:
        return find()
    except Exception as error:
        logger.debug("Not found ahead of a build", error=str(error))
        return None


def _import_plugins(loader: ModuleLoader, config: AgentConfig | None) -> None:
    """Every plugin of KT and of the packages is there for each creature, on or off."""
    specs = list_catalog_plugins()
    if config is not None:
        specs += resolve_plugin_specs(config.default_plugins or [])
        specs += [one for one in config.plugins or [] if isinstance(one, dict)]
    for package in list_packages():
        listed = [
            one
            for one in package.get("plugins") or ()
            if isinstance(one, dict) and not is_gone(one)
        ]
        if listed:
            _tried(partial(ensure_package_importable, package["name"]))
            _tried(partial(said_by_package, "plugin", str(listed[0].get("name"))))
        specs += [{**one, "type": "package"} for one in listed]
    for spec in specs:
        module = str(spec.get("module") or "")
        if module and spec.get("type", "package") == "package":
            _tried(partial(loader.import_only, module))


def _import_commands(loader: ModuleLoader) -> None:
    for package, entry in iter_package_user_command_entries():
        if module := entry.get("module"):
            _tried(partial(ensure_package_importable, package))
            _tried(partial(loader.import_only, module))


def _import_parts(loader: ModuleLoader, config: AgentConfig) -> None:
    """The tools, sub-agents and triggers that the config names, but for its own files:
    those are run anew for each creature."""
    for tool in config.tools:
        if tool.type == "builtin" and not is_removed(tool):
            _tried(partial(is_builtin_tool, tool.name))
    helpers = {one.name for one in config.subagents}
    if config.fork_enabled:
        helpers.add("fork")
    for name in helpers:
        _tried(partial(get_builtin_subagent_config, name))
    for entries, find in (
        (config.tools, resolve_package_tool),
        (config.subagents, resolve_package_subagent),
        (config.triggers, resolve_package_trigger),
    ):
        for entry in entries:
            if entry.type == "package":
                found = _tried(partial(from_package, entry, find))
                if module := getattr(found, "module", None):
                    _tried(partial(loader.import_only, module))


def _import_model(config: AgentConfig, model: Any) -> None:
    """What the model ``model``, or that of the config, is asked through, with the tools
    that it brings."""
    if model is not None and not isinstance(model, str):
        return
    profile = selected_profile(config, model)
    if profile is None or bound_creature_class(config, model) is not None:
        return
    import_provider(profile)
    _tried(lambda: _choosing_keys.first_usable)
    for name in profile.backend_native_tools:
        is_builtin_tool(name)


def _find_skills(config: AgentConfig, pwd: Any) -> None:
    """Asked as ``AgentInitMixin._init_skills`` asks, which takes the answer."""
    discover_skills.ahead(
        roots=resolve_skill_roots(config.package_config_refs),
        cwd=resolved(pwd) if pwd else Path.cwd(),
        agent_path=Path(config.agent_path) if config.agent_path else None,
        declared_package_skills=list(config.skills or []),
    )


__all__ = ["looked_ahead"]
