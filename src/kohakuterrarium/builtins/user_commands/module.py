"""Plugins, tools and sub-agents while they run: options, and turning them off / on."""

import json
import os
import shlex
import tempfile
from pathlib import Path
from typing import Any

import yaml

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.command_words.origins import said_origin
from kohakuterrarium.builtins.module_words import ModuleWords, together, why_held
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.core.tools.switch import (
    agent_tool_inventory,
    native_tool_inventory,
    subagent_inventory,
    switch_subagent,
    switch_tool,
)
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.modules.plugin.listing import same_place
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.utils.editor import chosen_editor, open_file


@register_user_command("module")
class ModuleCommand(BaseUserCommand):
    name = "module"
    aliases = ["modules", "mod"]
    description = (
        "List, inspect, turn on/off, or edit module options at runtime "
        "(plugins + tools + provider-native tools). "
        "/module enable|disable|set|edit|reset <name> …"
    )
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        agent = context.agent
        if agent is None:
            return UserCommandResult(error=say("There is no creature here."))

        try:
            tokens = shlex.split(args or "")
        except ValueError as exc:
            return UserCommandResult(
                error=say("Failed to parse arguments: {error}", error=exc)
            )

        sub = tokens[0].lower() if tokens else "list"
        rest = tokens[1:]

        match sub:
            case "list" | "":
                return UserCommandResult(output=_render_list(say, agent, rest))
            case "show":
                if not rest:
                    return UserCommandResult(error=say.usage("/module show <name>"))
                m, err = _resolve_or_error(say, agent, rest[0])
                if err:
                    return UserCommandResult(error=err)
                return UserCommandResult(output=_render_show_module(say, m))
            case "enable":
                return await _do_toggle(say, agent, rest, want=True)
            case "disable":
                return await _do_toggle(say, agent, rest, want=False)
            case "toggle":
                return await _do_toggle(say, agent, rest, want=None)
            case "set":
                return _do_set(say, agent, rest)
            case "edit":
                return _do_edit(say, agent, rest)
            case "reset":
                return _do_reset(say, agent, rest)
            case _:
                return UserCommandResult(
                    error=say(
                        "Unknown subcommand: {name!r}. Try /module (list / show / "
                        "enable / disable / toggle / set / edit / reset).",
                        name=sub,
                    )
                )


def _inventory(say: Say, agent: Any) -> list[dict[str, Any]]:
    """Return normalized records for every configurable module type; ``held`` of a tool
    says why the creature has not got it now though it is on."""
    out: list[dict[str, Any]] = []
    out.extend(_inventory_plugins(agent))
    out.extend(_as_modules("native_tool", native_tool_inventory(agent)))
    out.extend(_as_modules("tool", agent_tool_inventory(agent)))
    for tool in out:
        tool["held"] = why_held(tool, out, say.language)
    out.extend(subagent_inventory(agent))
    if callable(servers := getattr(agent, "mcp_inventory", None)):
        out += [{**one, "held": one["error"]} for one in servers()]
    return out


def _inventory_plugins(agent: Any) -> list[dict[str, Any]]:
    mgr = getattr(agent, "plugins", None)
    if not mgr:
        return []
    return [
        {
            "type": "plugin",
            "name": entry["name"],
            "description": entry.get("description", "") or "",
            "description_i18n": entry.get("description_i18n", {}),
            "schema": entry.get("schema", {}) or {},
            "options": entry.get("options", {}) or {},
            "enabled": entry.get("enabled", True),
            "priority": entry.get("priority"),
            **same_place(entry),
            "standing": entry.get("standing", ""),
        }
        for entry in mgr.list_plugins_with_options()
    ]


def _as_modules(kind: str, tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "type": kind,
            "name": entry["name"],
            "description": entry.get("description", ""),
            "description_i18n": entry.get("description_i18n", {}),
            "schema": entry.get("option_schema", {}),
            "options": entry.get("values", {}),
            "enabled": entry.get("enabled", True),
            "held_back_by": entry.get("held_back_by", ""),
            "origin": entry.get("origin"),
            "priority": None,
        }
        for entry in tools
    ]


def _resolve_or_error(
    say: Say, agent: Any, ref: str
) -> tuple[dict[str, Any] | None, str | None]:
    """Resolve a module reference, returning either its record or an error."""
    inv = _inventory(say, agent)
    if "/" in ref:
        type_part, _, name_part = ref.partition("/")
        for m in inv:
            if m["type"] == type_part and m["name"] == name_part:
                return m, None
        return None, say("Module not found: {name!r}", name=ref)
    matches = [m for m in inv if m["name"] == ref]
    if not matches:
        return None, say("Module not found: {name!r}", name=ref)
    if len(matches) > 1:
        types = ", ".join(f"{m['type']}/{ref}" for m in matches)
        return None, say(
            "Ambiguous: {name!r} matches multiple types. Use one of: {types}",
            name=ref,
            types=types,
        )
    return matches[0], None


def _status_glyph(m: dict[str, Any]) -> str:
    if m["enabled"] is True:
        return "◌" if m.get("held") else "●"
    if m["enabled"] is False:
        return "○"
    return "-"


def _sort_key(m: dict[str, Any]) -> tuple[int, str]:
    p = m.get("priority")
    return (50 if p is None else int(p), m["name"])


def _render_list(say: Say, agent: Any, rest: list[str]) -> str:
    inv = _inventory(say, agent)
    if rest:
        type_filter = rest[0]
        inv = [m for m in inv if m["type"] == type_filter]
    if not inv:
        return say("No configurable modules.")

    # Plugin priority order matches execution order; native tools remain alphabetical.
    out: list[str] = []
    plugins = [m for m in inv if m["type"] == "plugin"]
    native_tools = [m for m in inv if m["type"] == "native_tool"]
    tools = [m for m in inv if m["type"] == "tool"]
    subagents = [m for m in inv if m["type"] == "subagent"]

    if plugins:
        out.append(say("Plugins"))
        for label, want in (("Enabled", True), ("Disabled", False)):
            # an entry of several plugins is on while one of them is
            entries = [
                entry
                for entry in together(sorted(plugins, key=_sort_key))
                if any(m["enabled"] for m in entry) is want
            ]
            if not entries:
                continue
            out.append(f"  {say(label)}:")
            for entry in entries:
                if entry[0].get("group"):
                    out.append(f"    {ModuleWords(entry[0], say.language).group}:")
                for m in entry:
                    indent = "  " if m.get("group") else ""
                    out.append(indent + _format_row(say, m))

    if native_tools:
        if plugins:
            out.append("")
        out.append(say("Native tools"))
        for m in sorted(native_tools, key=_sort_key):
            out.append(_format_row(say, m))

    if tools:
        if plugins or native_tools:
            out.append("")
        out.append(say("Tools"))
        for m in sorted(tools, key=_sort_key):
            out.append(_format_row(say, m))

    if subagents:
        if plugins or native_tools or tools:
            out.append("")
        out.append(say("Sub-agents"))
        out += [_format_row(say, m) for m in sorted(subagents, key=_sort_key)]

    if servers := [m for m in inv if m["type"] == "mcp"]:
        if plugins or native_tools or tools or subagents:
            out.append("")
        out.append(say("MCP servers"))
        out += [_format_row(say, m) for m in sorted(servers, key=_sort_key)]

    out.append("")
    out.append(
        say(
            "Edit: {commands}",
            commands="/module show <name>  ·  /module set <name> <key> <value>",
        )
    )
    if native_tools or tools or subagents:
        out.append(
            say(
                "Turn a tool off / on: {commands}",
                commands="/module disable <tool>  ·  /module enable <tool>",
            )
        )
    return "\n".join(out)


def _format_row(say: Say, m: dict[str, Any]) -> str:
    glyph = _status_glyph(m)
    name = m["name"]
    pr = m.get("priority")
    pr_part = f"p{pr}" if pr is not None else "  "
    n_opts = len(m.get("schema") or {})
    opts_part = say("{n} opt", n=n_opts) if n_opts else "      "
    row = f"    {glyph} {name:<24} {pr_part:>4}  {opts_part}"
    origin = said_origin(m, say)
    if origin:
        row = f"{row}  {origin}"
    if m.get("held"):
        row = f"{row}  {m['held']}"
    return row.rstrip()


def _render_show_module(say: Say, m: dict[str, Any]) -> str:
    schema = m.get("schema") or {}
    options = m.get("options") or {}

    out: list[str] = [f"{m['type']}/{m['name']}"]
    if m.get("priority") is not None:
        out[-1] += "  " + say("(priority {n})", n=m["priority"])
    if m["enabled"] is not None:
        out[-1] += f"  [{say('enabled' if m['enabled'] else 'disabled')}]"
    if origin := said_origin(m, say):
        out.append("  " + say("from {origin}", origin=origin))
    words = ModuleWords(m, say.language)
    if words.group:
        out.append("  " + say("part of {name}", name=words.group))
    if words.about:
        out.append(f"  {words.about}")
    if now := words.standing or m.get("held"):
        out.append(f"  {now}")

    if not schema:
        out.append("")
        out.append("  " + say("No options that can be changed while running."))
        return "\n".join(out)

    out.append("")
    out.append("  " + say("Options:"))
    for key, spec in schema.items():
        spec = spec or {}
        kind = spec.get("type", "string")
        choices = spec.get("values")
        choice_part = f": {', '.join(map(str, choices))}" if choices else ""
        current = options.get(key, spec.get("default"))
        label = words.option(key, "label", spec)
        out.append(
            f"    {key}  [{say(kind)}{choice_part}]" + f"  {label or ''}".rstrip()
        )
        out.append(f"      = {current!r}")
        if doc := words.option(key, "doc", spec):
            out.append(f"      {doc}")
        for value, reason in (spec.get("disabled_values") or {}).items():
            out.append(
                "      "
                + say("unavailable: {value} — {reason}", value=value, reason=reason)
            )

    out.append("")
    out.append(
        "  "
        + say(
            "Edit: {commands}",
            commands=f"/module set {m['name']} <key> <value>  ·  /module edit {m['name']}",
        )
    )
    return "\n".join(out)


async def _do_toggle(
    say: Say, agent: Any, rest: list[str], *, want: bool | None
) -> UserCommandResult:
    if not rest:
        verb = "enable" if want is True else "disable" if want is False else "toggle"
        return UserCommandResult(error=say.usage(f"/module {verb} <name>"))
    m, err = _resolve_or_error(say, agent, rest[0])
    if err:
        return UserCommandResult(error=err)
    if m["type"] == "mcp":
        on = (not m["enabled"]) if want is None else want
        await agent.set_mcp_server_enabled(m["name"], on)
        turned = (
            "MCP server '{name}' turned on for this creature."
            if on
            else "MCP server '{name}' turned off for this creature."
        )
        return UserCommandResult(output=say(turned, name=m["name"]))
    if m["type"] != "plugin":
        return _toggle_tool(say, agent, m, want)
    mgr = agent.plugins
    name = m["name"]
    is_on = mgr.is_enabled(name)
    target = (not is_on) if want is None else want
    if target:
        if not mgr.enable(name):
            return UserCommandResult(error=say("Plugin not found: {name}", name=name))
        await mgr.load_pending()
        return UserCommandResult(output=say("Plugin '{name}' enabled.", name=name))
    if not mgr.disable(name):
        return UserCommandResult(error=say("Plugin not found: {name}", name=name))
    return UserCommandResult(output=say("Plugin '{name}' disabled.", name=name))


def _toggle_tool(
    say: Say, agent: Any, m: dict[str, Any], want: bool | None
) -> UserCommandResult:
    try:
        if m["type"] == "subagent":
            result = switch_subagent(agent, m["name"], want)
        else:
            result = switch_tool(
                agent, m["name"], want, provider_native=m["type"] == "native_tool"
            )
    except NotFoundError as exc:
        return UserCommandResult(error=str(exc))
    on = result["enabled"]
    if m["type"] == "subagent":
        turned = (
            "Sub-agent '{name}' turned on." if on else "Sub-agent '{name}' turned off."
        )
    else:
        off = "Tool '{name}' turned off, for its sub-agents too."
        turned = "Tool '{name}' turned on." if on else off
    lines = [say(turned, name=m["name"])]
    if result["warning"]:
        lines.append(result["warning"])
    return UserCommandResult(output="\n".join(lines))


def _do_set(say: Say, agent: Any, rest: list[str]) -> UserCommandResult:
    if len(rest) < 3:
        return UserCommandResult(error=say.usage("/module set <name> <key> <value>"))
    name_ref, key, *value_tokens = rest
    raw = " ".join(value_tokens)
    parsed = _parse_value(raw)
    m, err = _resolve_or_error(say, agent, name_ref)
    if err:
        return UserCommandResult(error=err)
    try:
        applied = _apply_options(agent, m, {key: parsed})
    except (KeyError, ValueError) as exc:
        return UserCommandResult(error=str(exc))
    return UserCommandResult(
        output=f"{m['type']}/{m['name']}.{key} = {applied.get(key)!r}"
    )


def _do_reset(say: Say, agent: Any, rest: list[str]) -> UserCommandResult:
    if not rest:
        return UserCommandResult(error=say.usage("/module reset <name> [<key>]"))
    name_ref = rest[0]
    key = rest[1] if len(rest) > 1 else None
    m, err = _resolve_or_error(say, agent, name_ref)
    if err:
        return UserCommandResult(error=err)
    if key is None:
        # Plugins materialize schema defaults, while native tools represent
        # default behavior with an empty override map.
        if m["type"] == "plugin":
            schema = m.get("schema") or {}
            defaults = {k: (s or {}).get("default") for k, s in schema.items()}
            try:
                _apply_options(agent, m, defaults)
            except (KeyError, ValueError) as exc:
                return UserCommandResult(error=str(exc))
            return UserCommandResult(
                output=say(
                    "Reset all options on {name} to defaults.",
                    name=f"plugin/{m['name']}",
                )
            )
        helper_name = (
            "native_tool_options" if m["type"] == "native_tool" else "tool_options"
        )
        helper = getattr(agent, helper_name, None)
        if helper is None:
            return UserCommandResult(
                error=say("{name} is not available here.", name=helper_name)
            )
        helper.set(m["name"], {})
        return UserCommandResult(
            output=say("Cleared overrides on {name}.", name=f"{m['type']}/{m['name']}")
        )

    schema = m.get("schema") or {}
    if key not in schema:
        return UserCommandResult(
            error=say(
                "Unknown option {key!r} for {name}.",
                key=key,
                name=f"{m['type']}/{m['name']}",
            )
        )
    if m["type"] == "tool":
        helper = getattr(agent, "tool_options", None)
        if helper is None:
            return UserCommandResult(
                error=say("{name} is not available here.", name="tool_options")
            )
        try:
            applied = helper.set(m["name"], {key: None})
        except (KeyError, ValueError) as exc:
            return UserCommandResult(error=str(exc))
        return UserCommandResult(
            output=(
                f"{m['type']}/{m['name']}.{key} = {applied.get(key)!r}  "
                + say("(config baseline)")
            )
        )
    default = (schema[key] or {}).get("default")
    try:
        _apply_options(agent, m, {key: default})
    except (KeyError, ValueError) as exc:
        return UserCommandResult(error=str(exc))
    return UserCommandResult(
        output=f"{m['type']}/{m['name']}.{key} = {default!r}  " + say("(default)")
    )


def _do_edit(say: Say, agent: Any, rest: list[str]) -> UserCommandResult:
    if not rest:
        return UserCommandResult(error=say.usage("/module edit <name>"))
    m, err = _resolve_or_error(say, agent, rest[0])
    if err:
        return UserCommandResult(error=err)
    schema = m.get("schema") or {}
    if not schema:
        return UserCommandResult(
            output=say(
                "{name} has no options that can be changed while running.",
                name=f"{m['type']}/{m['name']}",
            )
        )
    editor = chosen_editor()
    if not editor:
        return UserCommandResult(
            error=say(
                "No $EDITOR / $VISUAL set. "
                "Use /module set <name> <key> <value> for individual edits."
            )
        )
    try:
        edited = _spawn_editor_with_yaml(say, editor, m, schema)
    except RuntimeError as exc:
        return UserCommandResult(error=str(exc))
    if edited is None:
        return UserCommandResult(output=say("Edit cancelled (file unchanged)."))
    try:
        applied = _apply_options(agent, m, edited)
    except (KeyError, ValueError) as exc:
        return UserCommandResult(
            error=say("Validation failed: {error}. (No changes applied.)", error=exc)
        )
    return UserCommandResult(
        output=say.many(
            len(applied),
            "Saved {name} options. ({n} key active.)",
            "Saved {name} options. ({n} keys active.)",
            name=f"{m['type']}/{m['name']}",
        )
    )


def _apply_options(
    agent: Any, m: dict[str, Any], values: dict[str, Any]
) -> dict[str, Any]:
    """Apply module options and return the resulting active option mapping."""
    if m["type"] == "plugin":
        helper = getattr(agent, "plugin_options", None)
        if helper is None:
            raise RuntimeError("agent has no plugin_options helper")
        return helper.set(m["name"], values)
    if m["type"] == "native_tool":
        helper = getattr(agent, "native_tool_options", None)
        if helper is None:
            raise RuntimeError("agent has no native_tool_options helper")
        # Native-tool writes replace the entire override map, so partial updates
        # must merge with the current mapping first.
        current = dict(helper.get(m["name"]))
        current.update(values)
        return helper.set(m["name"], current)
    if m["type"] == "tool":
        helper = getattr(agent, "tool_options", None)
        if helper is None:
            raise RuntimeError("agent has no tool_options helper")
        return helper.set(m["name"], values)
    raise ValueError(f"Unsupported module type: {m['type']!r}")


def _parse_value(raw: str) -> Any:
    """Parse a value string permissively.

    JSON-detection: if the trimmed text starts with ``[`` ``{`` ``"``,
    a digit, ``+``, or ``-``, or equals one of the JSON literals
    ``true`` / ``false`` / ``null``, attempt ``json.loads``. On failure
    or non-match, return as a bare string. Empty string maps to None.
    """
    s = (raw or "").strip()
    if not s:
        return None
    if s in ("true", "false", "null"):
        return json.loads(s)
    if s[:1] in '[{"' or s[:1].isdigit() or s[:1] in "+-":
        try:
            return json.loads(s)
        except (TypeError, ValueError):
            return s
    return s


def _spawn_editor_with_yaml(
    say: Say, editor: list[str], m: dict[str, Any], schema: dict[str, Any]
) -> dict[str, Any] | None:
    """Open ``$EDITOR`` with the module's options as YAML.

    Returns the parsed dict on save, or ``None`` if the user closed the
    editor without modifying the file (we treat that as "cancel").
    Raises RuntimeError on YAML parse / I/O failures.
    """
    content = _build_yaml_template(say, m, schema)
    fd, path = tempfile.mkstemp(prefix=f"kt-module-{m['name']}-", suffix=".yaml")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        before_mtime = os.stat(path).st_mtime_ns

        try:
            rc = open_file(Path(path), editor)
        except OSError as exc:
            raise RuntimeError(
                say(
                    "The editor {editor} could not be started: {why}",
                    editor=editor[0],
                    why=exc,
                )
            ) from exc
        if rc != 0:
            raise RuntimeError(
                say(
                    "The editor ended with an error ({code}). Nothing was changed.",
                    code=rc,
                )
            )

        after_mtime = os.stat(path).st_mtime_ns
        if after_mtime == before_mtime:
            return None

        with open(path, encoding="utf-8") as f:
            edited_text = f.read()
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass

    try:
        parsed = yaml.safe_load(edited_text) or {}
    except yaml.YAMLError as exc:
        raise RuntimeError(
            say(
                "What you saved is not valid YAML, so nothing was changed: {why}",
                why=exc,
            )
        ) from exc
    if not isinstance(parsed, dict):
        raise RuntimeError(
            say(
                "What you saved has no line of the form name: value, "
                "so nothing was changed."
            )
        )
    return parsed


def _build_yaml_template(say: Say, m: dict[str, Any], schema: dict[str, Any]) -> str:
    """Build an editable YAML document containing current values and schema hints."""
    options = m.get("options") or {}
    lines: list[str] = []
    lines.append(f"# {m['type']}/{m['name']}")
    words = ModuleWords(m, say.language)
    if words.about:
        lines.append(f"# {words.about}")
    how = say(
        "Change the values below. Saving takes them, "
        "closing without saving keeps the old ones."
    )
    lines.append(f"# {how}")
    lines.append("")
    for key, spec in schema.items():
        spec = spec or {}
        kind = spec.get("type", "string")
        choices = spec.get("values")
        choice_part = f"  ({', '.join(map(str, choices))})" if choices else ""
        if doc := words.option(key, "doc", spec):
            lines.append(f"# {doc}")
        lines.append("# " + say("kind: {kind}", kind=f"{kind}{choice_part}"))
        current = options.get(key, spec.get("default"))
        try:
            rendered = yaml.safe_dump(
                {key: current}, default_flow_style=False, sort_keys=False
            ).rstrip("\n")
        except yaml.YAMLError:
            rendered = f"{key}: {current!r}"
        lines.append(rendered)
        lines.append("")
    return "\n".join(lines)
