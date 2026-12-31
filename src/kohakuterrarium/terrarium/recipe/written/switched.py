"""What was switched and set for a creature in its conversation, as part of its config."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

import kohakuterrarium.builtins.plugins.permgate.asking as asking
import kohakuterrarium.builtins.plugins.permgate.own_word as own_word
from kohakuterrarium.bootstrap.triggers import trigger_ids
from kohakuterrarium.builtins.plugin_catalog import (
    is_default_on,
    lookup_plugin,
    resolve_plugin_specs,
)
from kohakuterrarium.builtins.plugins.permgate.remembered import context_of
from kohakuterrarium.builtins.tool_catalog import get_builtin_tool, is_builtin_tool
from kohakuterrarium.core.agent.mcp import CALL_TOOLS, RESOURCE_TOOLS
from kohakuterrarium.core.agent.tools.provider_tools import offered_tools
from kohakuterrarium.core.config.creature_servers import (
    ADDED,
    CREATURE,
    EVERYONE,
    PROJECT,
    SESSION,
    plain,
)
from kohakuterrarium.core.config.types import (
    AgentConfig,
    ToolConfigItem,
    TriggerConfig,
)
from kohakuterrarium.core.memory.model import TOOL_NAME as MEMORY_TOOL
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.modules.trigger import (
    ChannelTrigger,
    SchedulerTrigger,
    TimerTrigger,
)
from kohakuterrarium.modules.trigger.times import time_of
from kohakuterrarium.packages.resolve import declared_by
from kohakuterrarium.terrarium.tools.group import GROUP_TOOL_NAMES
from kohakuterrarium.utils.tool_names import current_tool_name

GATE = "permgate"
FORK = "fork"
# KT gives these to a creature, whether its config lists them or not.
_GIVEN_BY_KT = ("info", "skill", *GROUP_TOOL_NAMES)

# What a config has no place for, by kind.
TOOL, SUBAGENT, PLUGIN, SKILL, OPTIONS, SERVER, WAKE, PROMPT, KEY = (
    "tool",
    "subagent",
    "plugin",
    "skill",
    "options",
    "server",
    "wake",
    "prompt",
    "key",
)


@dataclass
class AsSet:
    """A config with what was switched and set, and ``{kind, name}`` of each thing that
    a config has no place for."""

    config: AgentConfig
    left: list[dict[str, str]] = field(default_factory=list)

    def leave(self, kind: str, name: str) -> None:
        if (one := {"kind": kind, "name": name}) not in self.left:
            self.left.append(one)


def as_it_is_set(
    config: AgentConfig, creature: Any, defaults: Mapping[str, Any]
) -> AsSet:
    """``config``, that of ``creature`` in a manifest, with its settings of now.

    ``config`` is changed. ``defaults`` are those for every new creature, by kind and
    name of the module: what they give is no setting of this one.
    """
    found = AsSet(config)
    if is_guest(creature):
        return found
    agent = creature.agent
    _tools_off(found, agent)
    _tool_options(found, agent, defaults)
    _plugins(found, agent, defaults.get("plugin") or {})
    _skills(found, agent)
    _servers(found, agent)
    _wakes(found, agent)
    _prompt(found, agent)
    _key(found, agent)
    return found


def _tools_off(found: AsSet, agent: Any) -> None:
    config, off = found.config, agent.disabled_tools
    listed = {current_tool_name(one.name) for one in config.tools}
    helpers = {one.name for one in config.subagents}
    config.tools = [
        one for one in config.tools if current_tool_name(one.name) not in off
    ]
    config.subagents = [one for one in config.subagents if one.name not in off]
    from_outside = {*offered_tools(agent), *CALL_TOOLS, *RESOURCE_TOOLS}
    for name in sorted(off):
        if agent.registry.get_subagent(name) is not None or name in helpers:
            if name == FORK:
                config.fork_enabled = False
            elif name not in helpers:
                found.leave(SUBAGENT, name)
        elif name in from_outside or _is_native(agent, name):
            config.disable_provider_tools = [*config.disable_provider_tools, name]
        elif name == MEMORY_TOOL:
            config.memory = {**config.memory, "enabled": False}
        elif name not in listed or name in _GIVEN_BY_KT:
            found.leave(TOOL, name)


def _is_native(agent: Any, name: str) -> bool:
    tool = agent.registry.get_tool(name) or get_builtin_tool(name)
    return bool(getattr(tool, "is_provider_native", False))


def _tool_options(found: AsSet, agent: Any, defaults: Mapping[str, Any]) -> None:
    for native, kind in ((False, "tool"), (True, "native_tool")):
        helper = agent.native_tool_options if native else agent.tool_options
        for name, values in helper.set_in_session().items():
            schema = _schema_of(agent, name, native=native)
            given = _given(defaults.get(kind), name)
            if values.keys() - schema.keys() or name in agent.disabled_tools:
                if any(given.get(key) != value for key, value in values.items()):
                    found.leave(OPTIONS, name)
                continue
            entry = _tool_entry(found.config.tools, name)
            before = entry.options if entry is not None else {}
            # A service's own tool has only the values it was given last.
            now = values if native else {**before, **values}
            options = _options(before, now, {*values, *before}, given, schema)
            if options == before:
                continue
            if entry is not None:
                entry.options = options
            elif is_builtin_tool(name):
                found.config.tools.append(ToolConfigItem(name=name, options=options))
            else:
                found.leave(OPTIONS, name)
        for name in defaults.get(kind) or {}:
            if _differs_unsaid(found, agent, name, defaults[kind], native=native):
                found.leave(OPTIONS, name)


def _differs_unsaid(
    found: AsSet, agent: Any, name: str, defaults: Mapping[str, Any], *, native: bool
) -> bool:
    """Whether a tool works with KT's own value where every new creature gets another,
    while neither its config nor the conversation states one."""
    if name in agent.disabled_tools:
        return False
    helper = agent.native_tool_options if native else agent.tool_options
    entry = _tool_entry(found.config.tools, name)
    stated = {*(entry.options if entry else ()), *helper.set_in_session().get(name, {})}
    schema = _schema_of(agent, name, native=native)
    return any(
        value is not None and value != schema[key].get("default")
        for key, value in _given(defaults, name).items()
        if key in schema and key not in stated
    )


def _schema_of(agent: Any, name: str, *, native: bool) -> dict[str, Any]:
    """The options that a tool has; none for one that is not here now."""
    declared = "provider_native_option_schema" if native else "runtime_option_schema"
    schema = getattr(agent.registry.get_tool(name), declared, None)
    return (schema() if callable(schema) else None) or {}


def _tool_entry(tools: Iterable[ToolConfigItem], name: str) -> ToolConfigItem | None:
    return next((one for one in tools if current_tool_name(one.name) == name), None)


def _given(defaults: Mapping[str, Any] | None, name: str) -> dict[str, Any]:
    return ((defaults or {}).get(name) or {}).get("options") or {}


def _options(
    before: Mapping[str, Any],
    now: Mapping[str, Any],
    keys: Iterable[str],
    given: Mapping[str, Any],
    schema: Mapping[str, Any],
) -> dict[str, Any]:
    """The options ``before`` of a config with the values ``now`` of ``keys``.

    What a new creature has anyway, as ``given`` to every one or by default, is left out.
    """
    options = dict(before)
    for key in keys:
        usual = (schema.get(key) or {}).get("default")
        value = now.get(key, usual)
        if value == before.get(key, given.get(key, usual)):
            continue
        if value is None and key not in given:
            options.pop(key, None)
        else:
            options[key] = value
    return options


def _plugins(found: AsSet, agent: Any, defaults: Mapping[str, Any]) -> None:
    manager, config = agent.plugins, found.config
    entries = {
        one["name"]: one for one in map(_as_entry, config.plugins) if one.get("name")
    }
    by_name = {one["name"] for one in resolve_plugin_specs(config.default_plugins)}
    changed: dict[str, dict[str, Any]] = {}
    for row in manager.list_plugins():
        name = row["name"]
        entry = entries.get(name)
        before = entry or {"name": name}
        stated = (
            before.get("enabled", True) is not False
            if entry is not None or name in by_name
            else None
        )
        on = _wanted(agent, name, stated, defaults.get(name) or {})
        options = _plugin_options(agent, name, before.get("options") or {}, defaults)
        now = {key: value for key, value in before.items() if key != "options"}
        if on is not None:
            now.pop("enabled", None)
            now |= {} if on else {"enabled": False}
        elif stated is None and options:
            # An entry turns a plugin on unless it says otherwise.
            now |= {} if manager.is_enabled(name) else {"enabled": False}
        if options:
            now["options"] = options
        if now == before and not (on and entry is None):
            continue
        if entry is not None or _is_known(name):
            changed[name] = now
        elif on is False or options:
            found.leave(PLUGIN if on is False else OPTIONS, name)
    config.plugins = [
        changed.pop(_as_entry(one).get("name"), one) for one in config.plugins
    ]
    config.plugins += changed.values()
    applied = agent.plugin_options.list()
    for name, values in agent.plugin_options.set_in_session().items():
        if name not in applied and values != _given(defaults, name):
            found.leave(OPTIONS, name)


def _is_known(name: str) -> bool:
    """Whether a config finds the plugin by its name alone."""
    return lookup_plugin(name) is not None or declared_by("plugins", name) is not None


def _as_entry(entry: Any) -> dict[str, Any]:
    return {"name": entry} if isinstance(entry, str) else dict(entry)


def _wanted(
    agent: Any, name: str, stated: bool | None, given: Mapping[str, Any]
) -> bool | None:
    """Whether the config has to turn a plugin on or off; None where it need not.

    ``stated`` is what the config says already, None for nothing, and ``given`` what
    every new creature gets.
    """
    on = bool(agent.plugins.is_enabled(name))
    if name == GATE:
        word = own_word.read(context_of(agent))[0]
        if not word or (word == asking.ASK) == stated:
            return None
        return word == asking.ASK
    usual = is_default_on(name) if stated is None else stated
    if stated is None and "enabled" in given:
        usual = bool(given["enabled"])
        if not on and name not in agent.plugins.off_by_hand():
            return None
    return None if on == usual else on


def _plugin_options(
    agent: Any, name: str, before: Mapping[str, Any], defaults: Mapping[str, Any]
) -> dict[str, Any]:
    values = agent.plugin_options.get(name)
    if not values:
        return dict(before)
    plugin = agent.plugins.get_plugin(name)
    stated = plugin.current_options(dict(before))
    schema = plugin.option_schema() or {}
    given = _given(defaults, name)
    options = _options(stated, plugin.get_options(), values, given, schema)
    return dict(before) if options == stated else options


def _skills(found: AsSet, agent: Any) -> None:
    config = found.config
    for name, on in agent.skills.switched().items():
        if (skill := agent.skills.get(name)) is None:
            continue
        packaged = skill.origin.startswith("package")
        # A config turns on the skills of packages; the others are on by themselves.
        usual = not packaged or name in config.skills or "*" in config.skills
        if on == usual:
            continue
        if on:
            config.skills = [*config.skills, name]
        elif name in config.skills and "*" not in config.skills:
            config.skills = [one for one in config.skills if one != name]
        else:
            found.leave(SKILL, name)


def _servers(found: AsSet, agent: Any) -> None:
    config, servers = found.config, agent.mcp_servers()
    entries: dict[str, Any] = {}
    for entry in config.mcp_servers:
        name = str(entry.get("name") or "")
        if not entry.get(ADDED):
            entries[name] = entry
    for name, server in servers.items():
        off = {} if server.enabled else {"enabled": False}
        if server.source in (SESSION, CREATURE):
            entries[name] = {**plain(server.entry), **off}
        elif name not in agent.mcp_switches:
            continue
        elif server.source == PROJECT:
            found.leave(SERVER, name)
        elif server.source == EVERYONE:
            entries[name] = {"name": name, "enabled": server.enabled}
        else:
            entries[name] = {**entries[name], "enabled": server.enabled}
    config.mcp_servers = [*entries.values()]


def _wakes(found: AsSet, agent: Any) -> None:
    config, manager = found.config, agent.trigger_manager
    there = dict(manager.by_id())
    kept = []
    for entry, name in zip(config.triggers, trigger_ids(config.triggers)):
        if name in manager.configured or name not in manager.dropped:
            kept.append(entry)
            there.pop(name, None)
    for name, trigger in there.items():
        if (when := time_of(trigger)) is not None:
            kept.append(
                TriggerConfig(
                    type=_kind_of(trigger),
                    name=name,
                    prompt=trigger.prompt,
                    options=when,
                )
            )
        elif trigger.resumable and not isinstance(trigger, ChannelTrigger):
            found.leave(WAKE, name)
    config.triggers = kept


def _kind_of(trigger: Any) -> str:
    if isinstance(trigger, TimerTrigger):
        return "timer"
    return "schedule" if isinstance(trigger, SchedulerTrigger) else "happening"


def _prompt(found: AsSet, agent: Any) -> None:
    config = found.config
    if agent.prompt_is_replaced:
        # It has the parts that KT writes for this one creature.
        found.leave(PROMPT, "")
        return
    texts = [config.system_prompt, *agent.prompt_additions]
    config.system_prompt = "\n\n".join(text for text in texts if text)


def _key(found: AsSet, agent: Any) -> None:
    if not (chosen := agent.key_choice):
        return
    keys = getattr(agent.llm, "keys", None)
    if keys is not None and keys.provider == chosen.get("provider"):
        found.config.key_name = chosen.get("name", "")
    else:
        found.leave(KEY, chosen.get("name", ""))


__all__ = ["AsSet", "as_it_is_set"]
