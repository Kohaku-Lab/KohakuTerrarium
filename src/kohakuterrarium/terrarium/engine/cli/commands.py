"""Dispatch engine-aware slash commands from the TUI runner.

Keeps trusted-context construction and ``needs_engine`` dispatch together.
Typed ``/drives`` / ``/goal`` subcommands must run against a trusted local-console
context (a live service + focused creature + explicit operator authority) so they
reach the Drive service instead of the engine-agnostic agent pipeline, which
returns "unavailable".
"""

from typing import Any

from kohakuterrarium.builtins.ktui.words import reason_of, say
from kohakuterrarium.modules.user_command.base import (
    UserCommandContext,
    parse_slash_command,
)
from kohakuterrarium.session.command_answers import keep_answer
from kohakuterrarium.terrarium.engine.cli.terminal_input import reads_terminal
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.language import system_language


def _engine_command_context(
    focus: Any, engine: Terrarium, focus_creature_id: str, commands: dict
) -> UserCommandContext:
    """Build the trusted local-console context for engine-aware commands.

    The terrarium layer may provide a local service and explicit operator authority.
    Other adapters remain unprivileged unless they deliberately grant that authority.
    """
    ctx = UserCommandContext(
        agent=focus, session=focus.session, language=system_language()
    )
    ctx.extra["command_registry"] = commands
    ctx.extra["service"] = LocalTerrariumService(engine)
    ctx.extra["engine"] = engine
    ctx.extra["creature_id"] = focus_creature_id
    ctx.extra["principal"] = "user:local"
    ctx.extra["is_operator"] = True
    return ctx


def open_engine_commands(engine: Terrarium, creature: Any) -> None:
    """Let the commands typed at the plain terminal input of ``creature`` reach the engine.

    Nothing happens for another input: who writes there is not the user of this process.
    """
    agent = creature.agent
    if not reads_terminal(agent.input):
        return
    trusted = _engine_command_context(agent, engine, creature.creature_id, {}).extra
    del trusted["command_registry"]
    agent._user_command_context.extra.update(trusted)


def _build_command_aliases(commands: dict) -> dict[str, str]:
    """Alias -> canonical-name map for the given registry."""
    aliases: dict[str, str] = {}
    for name, cmd in commands.items():
        for alias in getattr(cmd, "aliases", None) or []:
            aliases[alias] = name
    return aliases


def _creature_of_tab(engine: Terrarium, focus_creature_id: str, tab: str) -> Any:
    """The creature of a tab while it is in the focus's graph, else None.

    A merge or a split gives creatures another graph, so it is asked each time.
    """
    try:
        creature = engine.get_creature(tab)
        focus = engine.get_creature(focus_creature_id)
    except KeyError:
        return None
    return creature if creature.graph_id == focus.graph_id else None


def _active_command_target(
    tui: Any, engine: Terrarium, focus: Any, focus_creature_id: str
) -> tuple[str, Any]:
    """Resolve the active creature targeted by the next engine-aware command.

    Commands follow the active creature tab for execution and rendering. Channel,
    unknown, and out-of-graph tabs fall back to the launch focus.
    """
    getter = getattr(tui, "get_active_tab", None)
    active = getter() if callable(getter) else None
    if active and not active.startswith("#"):
        creature = _creature_of_tab(engine, focus_creature_id, active)
        if creature is not None:
            return active, creature.agent
    return focus_creature_id, focus


def _live_command_registry(agent: Any, fallback: dict) -> dict:
    """Return the agent's current aggregated slash-command registry.

    Reading the live registry reflects plugin enablement changes; the fallback
    supports lightweight agents that do not aggregate commands themselves.
    """
    lister = getattr(agent, "list_user_commands", None)
    if callable(lister):
        live = lister()
        if live:
            return dict(live)
    return dict(fallback)


async def _dispatch_active_engine_command(
    text: str,
    tui: Any,
    engine: Terrarium,
    focus: Any,
    focus_creature_id: str,
    fallback_commands: dict,
) -> bool:
    """Dispatch an engine-aware command against the active creature tab.

    The selected agent supplies the live command registry, and the same creature
    target governs both service execution and notice rendering.
    """
    creature_id, agent = _active_command_target(tui, engine, focus, focus_creature_id)
    commands = _live_command_registry(agent, fallback_commands)
    aliases = _build_command_aliases(commands)
    ctx = _engine_command_context(agent, engine, creature_id, commands)
    return await _dispatch_engine_command(text, tui, commands, aliases, ctx)


async def _dispatch_engine_command(
    text: str,
    tui: Any,
    commands: dict,
    aliases: dict[str, str],
    cmd_context: UserCommandContext,
) -> bool:
    """Run an engine-aware (`needs_engine`) slash command with the trusted context.

    Returns True when the command was handled here (the runner should
    ``continue``), False to fall through to the normal per-tab injection. Only
    commands whose registry entry declares ``needs_engine`` are intercepted;
    everything else (``/model``, ``/clear``, …) still routes to the active
    creature's own pipeline. The result renders as a system notice on the focused
    creature's tab.
    """
    name, args = parse_slash_command(text)
    name = aliases.get(name, name)
    cmd = commands.get(name)
    if cmd is None or not getattr(cmd, "needs_engine", False):
        return False
    target = cmd_context.extra.get("creature_id", "")
    try:
        result = await cmd.execute(args or "", cmd_context)
    except Exception as exc:
        tui.add_system_notice(
            reason_of(exc), command=f"/{name}", error=True, target=target
        )
        return True
    if result is not None:
        keep_answer(cmd_context.agent, text, result)
    if result is None:
        tui.add_system_notice(
            say("Unknown command: /{name}", name=name),
            command=f"/{name}",
            error=True,
            target=target,
        )
    elif getattr(result, "error", None):
        tui.add_system_notice(
            result.error, command=f"/{name}", error=True, target=target
        )
    elif getattr(result, "output", None):
        tui.add_system_notice(result.output, command=f"/{name}", target=target)
    return True


__all__ = [
    "_build_command_aliases",
    "_creature_of_tab",
    "_dispatch_active_engine_command",
    "_dispatch_engine_command",
    "_engine_command_context",
]
