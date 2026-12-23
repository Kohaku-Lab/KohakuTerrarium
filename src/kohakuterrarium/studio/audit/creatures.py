"""What the running creatures of one engine leave open."""

from collections.abc import Callable
from typing import Any

import kohakuterrarium.builtins.plugins.permgate.asking as asking
import kohakuterrarium.builtins.plugins.permgate.remembered as remembered
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.studio.audit.finding import OWNER, Finding
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium


def creature_findings(engine: Terrarium) -> list[Finding]:
    """The findings of every creature that runs in ``engine``."""
    creatures = engine.list_creatures()
    rules: tuple[tuple[str, Callable[[Any], bool]], ...] = (
        ("creatures.free", _never_asks),
        ("sandbox.commands", _commands_unconfined),
        ("browser.own_servers", _opens_own_servers),
    )
    found = []
    for name, applies in rules:
        items = tuple(_item(c, c.name) for c in creatures if applies(c.agent))
        if items:
            found.append(Finding(name, OWNER, items=items, fix="session"))
    allowed = _always_allowed(creatures)
    if allowed:
        found.append(
            Finding("approvals.remembered", OWNER, items=allowed, fix="forget")
        )
    return found


def forget(engine: Terrarium, creature_id: str, tool: str) -> bool:
    """Ask about ``tool`` again in the session of ``creature_id``."""
    try:
        agent = engine.get_creature(creature_id).agent
    except KeyError as exc:
        raise NotFoundError(f"creature {creature_id!r} does not run") from exc
    return remembered.take_back(remembered.context_of(agent), tool)


def _item(creature: Creature, label: str, **more: str) -> dict[str, str]:
    return {
        "label": label,
        "session": creature.graph_id,
        "creature": creature.creature_id,
        **more,
    }


def _always_allowed(creatures: list[Creature]) -> tuple[dict[str, str], ...]:
    """One item per session and tool; the list belongs to the session."""
    sessions = {creature.graph_id: creature for creature in reversed(creatures)}
    return tuple(
        _item(creature, tool, tool=tool, detail=creature.name)
        for creature in sessions.values()
        for tool in remembered.allowed_tools(remembered.context_of(creature.agent))
    )


def _active(agent: Any, name: str) -> Any:
    """The plugin ``name`` of ``agent`` while it is switched on."""
    plugins = getattr(agent, "plugins", None)
    if not plugins or not plugins.is_enabled(name):
        return None
    return plugins.get_plugin(name)


def _never_asks(agent: Any) -> bool:
    if _active(agent, "permgate") is None:
        return True
    return asking.is_off(asking.file_for(remembered.context_of(agent)))


def _commands_unconfined(agent: Any) -> bool:
    sandbox = _active(agent, "sandbox")
    return sandbox is not None and sandbox.leaves_commands_free()


def _opens_own_servers(agent: Any) -> bool:
    browser = _active(agent, "browser")
    return browser is not None and bool(browser.get_options().get("allow_host_api"))


__all__ = ["creature_findings", "forget"]
