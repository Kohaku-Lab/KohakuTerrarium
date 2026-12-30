"""Initialize new creatures from a single captured module-defaults snapshot."""

from typing import Any

from kohakuterrarium.llm.profiles.login_consent import ensure_recorded
from kohakuterrarium.studio.identity.module_defaults import load_defaults
from kohakuterrarium.studio.setup.approvals import decide, gate_defaults
from kohakuterrarium.terrarium.creature.settling import apply_defaults
from kohakuterrarium.terrarium.service.service import TerrariumService


def session_defaults(watched: bool) -> dict[str, Any]:
    """The defaults of a new session, and of a creature that the user adds to one.

    A session that a person sees also gets the approvals of this install. They and
    the logins it may read are settled with the first session of any kind, so that
    one nobody sees does not make a new install look like one in use.
    """
    ensure_recorded()
    decide()
    return load_defaults(watched=watched)


def guard_defaults() -> dict[str, Any]:
    """What a new session that a person sees starts with, by plugin (blocking)."""
    return session_defaults(True).get("plugin") or {}


def asking_first() -> dict[str, Any]:
    """The settings of a creature added in a terminal session, which has only the gate."""
    return {"defaults": gate_defaults()}


async def initialize_modules(
    service: TerrariumService, creature_id: str, defaults: dict[str, Any]
) -> None:
    """Apply defaults to available modules, preserving explicit creature fields."""
    await apply_defaults(service, creature_id, defaults)
