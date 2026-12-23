"""Read the engine's host-resources flag from inside a creature."""

import weakref
from typing import Any

from kohakuterrarium.utils.limits import limits_of

# Environment registration key for the live engine weakref. Group tools
# read it via ``ToolContext.environment.get(TERRARIUM_ENGINE_KEY)`` to
# resolve the engine without a global singleton.
TERRARIUM_ENGINE_KEY = "terrarium_engine"


def host_resources_allowed(source: Any) -> bool:
    """Return whether the creature behind ``source`` may use host-wide resources.

    ``source`` may be a ``ToolContext``, a ``PluginContext``, a bound trigger,
    an ``Agent`` or a ``Creature``. A source outside any Terrarium (a solo
    agent, or one whose engine is gone) counts as allowed; a creature with limits
    never does.
    """
    if limits_of(getattr(source, "host_agent", None) or source) is not None:
        return False
    engine = engine_of(source)
    return engine is None or bool(getattr(engine, "host_resources", True))


def engine_of(source: Any) -> Any:
    """The engine that runs the creature behind ``source``, or None."""
    environment = _environment_of(source)
    engine = environment.get(TERRARIUM_ENGINE_KEY) if environment is not None else None
    return engine() if isinstance(engine, weakref.ref) else engine


def _environment_of(source: Any) -> Any:
    environment = getattr(source, "environment", None)
    if environment is not None:
        return environment
    agent = getattr(source, "host_agent", None) or getattr(source, "agent", None)
    return getattr(agent, "environment", None) if agent is not None else None
