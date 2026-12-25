"""Inspect, override, or reset provider-native tool options for an agent."""

import shlex
from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)


@register_user_command("tool_options")
class ToolOptionsCommand(BaseUserCommand):
    name = "tool_options"
    aliases = ["tool-options", "tooloptions"]
    description = (
        "View or override provider-native tool options for this session "
        "(e.g. /tool_options <tool> <option>=<value>)"
    )
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        agent = context.agent
        if agent is None:
            return UserCommandResult(error=say("There is no creature here."))
        helper = getattr(agent, "native_tool_options", None)
        if helper is None:
            return UserCommandResult(
                error=say("This creature does not expose native_tool_options."),
            )

        try:
            tokens = shlex.split(args or "")
        except ValueError as exc:
            return UserCommandResult(
                error=say("Failed to parse arguments: {error}", error=exc)
            )

        if not tokens:
            return UserCommandResult(output=_render_overview(say, agent))

        tool_name = tokens[0]
        schema = _schema_for(agent, tool_name)
        if schema is None:
            return UserCommandResult(
                error=say(
                    "Tool {name!r} is not a registered provider-native tool on this creature.",
                    name=tool_name,
                )
            )

        rest = tokens[1:]
        if not rest:
            return UserCommandResult(
                output=_render_one_tool(say, agent, tool_name, helper, schema),
            )

        if any(t in {"--reset", "-r", "reset"} for t in rest):
            try:
                helper.set(tool_name, {})
            except ValueError as exc:
                return UserCommandResult(error=str(exc))
            return UserCommandResult(
                output=say("Reset {name} options.", name=tool_name)
            )

        try:
            updates = _parse_assignments(say, rest)
        except ValueError as exc:
            return UserCommandResult(error=str(exc))

        merged = dict(helper.get(tool_name))
        for key, raw in updates.items():
            merged[key] = raw

        try:
            applied = helper.set(tool_name, merged)
        except ValueError as exc:
            return UserCommandResult(error=str(exc))
        if not applied:
            return UserCommandResult(
                output=say("Cleared {name} options.", name=tool_name)
            )
        rendered = ", ".join(f"{k}={v}" for k, v in sorted(applied.items()))
        return UserCommandResult(
            output=say("Set {name}: {options}", name=tool_name, options=rendered)
        )


def _schema_for(agent: Any, tool_name: str) -> dict[str, Any] | None:
    registry = getattr(agent, "registry", None)
    if registry is None:
        return None
    tool = registry.get_tool(tool_name)
    if tool is None or not getattr(tool, "is_provider_native", False):
        return None
    schema_fn = getattr(type(tool), "provider_native_option_schema", None)
    if not callable(schema_fn):
        return {}
    try:
        return schema_fn() or {}
    except Exception:
        return {}


def _parse_assignments(say: Say, tokens: list[str]) -> dict[str, str]:
    pairs: dict[str, str] = {}
    for tok in tokens:
        if "=" not in tok:
            raise ValueError(say("Expected key=value, got {text!r}", text=tok))
        key, _, raw = tok.partition("=")
        key = key.strip()
        if not key:
            raise ValueError(say("Missing key in {text!r}", text=tok))
        pairs[key] = raw
    return pairs


def _render_overview(say: Say, agent: Any) -> str:
    lines: list[str] = []
    registry = getattr(agent, "registry", None)
    if registry is None:
        return say("There is no list of tools here.")
    helper = getattr(agent, "native_tool_options", None)
    for name in sorted(registry.list_tools()):
        tool = registry.get_tool(name)
        if tool is None or not getattr(tool, "is_provider_native", False):
            continue
        schema = _schema_for(agent, name) or {}
        if not schema:
            continue
        values = helper.get(name) if helper else {}
        summary = (
            ", ".join(f"{k}={v}" for k, v in sorted(values.items()))
            if values
            else say("(defaults)")
        )
        lines.append(f"{name}: {summary}")
    if not lines:
        return say("No provider-native tools with editable options on this creature.")
    lines.append("")
    lines.append(say("Edit with: /tool_options <tool> key=value …  (or --reset)"))
    return "\n".join(lines)


def _render_one_tool(
    say: Say, agent: Any, tool_name: str, helper: Any, schema: dict[str, Any]
) -> str:
    values = helper.get(tool_name) if helper else {}
    out: list[str] = [say("Tool: {name}", name=tool_name)]
    if not schema:
        out.append("  " + say("(no editable options)"))
        return "\n".join(out)
    out.append("  " + say("options:"))
    for key, spec in schema.items():
        kind = spec.get("type", "string")
        choices = spec.get("values") or spec.get("suggestions") or []
        choice_hint = (
            f"  [{kind}: {', '.join(str(v) for v in choices)}]"
            if choices
            else f"  [{kind}]"
        )
        current = values.get(key, spec.get("default"))
        out.append(f"    {key} = {current!r}{choice_hint}")
    out.append("")
    out.append(
        "  "
        + say(
            "Edit: /tool_options {name} key=value …  (--reset to clear)", name=tool_name
        )
    )
    return "\n".join(out)
