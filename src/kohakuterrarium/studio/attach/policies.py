"""Advertise live attachment surfaces for creatures and graph sessions.

``IO`` requires an input-capable creature, ``LOG`` is process-wide, ``OBSERVER``
requires graph channels, and ``TRACE`` represents a live session event stream.
Advertisements are order-stable and may contain several policies at once.
"""

from enum import Enum
from typing import Any

from kohakuterrarium.studio._runtime import local_service
from kohakuterrarium.studio.node.sessions.here import (
    directory_of,
    is_session_here,
    session_of_creature,
)
from kohakuterrarium.terrarium.creature.ops import (
    attach_policies_for,
    session_attach_policies_for,
)
from kohakuterrarium.terrarium.service.service import TerrariumService


class Policy(str, Enum):
    """Stable string codes for the four live attachment surfaces."""

    IO = "io"
    LOG = "log"
    OBSERVER = "observer"
    TRACE = "trace"


def get_policies(creature_id: str, manager: Any | None = None) -> list[Policy]:
    """Return order-stable policies for a manager-owned creature.

    Without a manager or matching live agent, only the engine-independent ``LOG`` and
    ``TRACE`` baseline can be advertised.
    """
    policies: list[Policy] = [Policy.LOG, Policy.TRACE]

    if manager is None:
        return policies

    agents = getattr(manager, "_agents", {}) or {}
    agent = agents.get(creature_id)
    if agent is None:
        return policies

    # Bidirectional attachment requires an input module to receive client messages.
    inp = getattr(agent, "input_module", None) or getattr(agent, "_input", None)
    if inp is not None:
        policies.insert(0, Policy.IO)

    # Observation is meaningful only when the creature participates in channels.
    channels = getattr(agent, "_channels", None) or getattr(agent, "channels", None)
    if channels:
        policies.append(Policy.OBSERVER)

    return policies


def get_graph_policies(session_id: str, manager: Any | None = None) -> list[Policy]:
    """Return policies for a manager-owned graph session.

    Graphs advertise observation and the engine-independent baseline. ``IO`` requires
    a root agent that owns the user-facing graph interaction.
    """
    policies: list[Policy] = [Policy.LOG, Policy.OBSERVER, Policy.TRACE]

    if manager is None:
        return policies

    runtimes = getattr(manager, "_terrariums", {}) or {}
    runtime = runtimes.get(session_id)
    if runtime is None:
        return policies

    root = getattr(runtime, "root", None) or getattr(runtime, "_root_agent", None)
    if root is not None:
        policies.insert(0, Policy.IO)

    return policies


def get_creature_policies(service: TerrariumService, creature_id: str) -> list[Policy]:
    """Return best-effort policies for an engine-hosted creature.

    An unknown creature, or one on another machine, gets the baseline: hints are no
    gates.
    """
    here = local_service(service)
    if here is not None and creature_id in here.engine:
        return [Policy(p) for p in attach_policies_for(here.engine, creature_id)]
    if (session_id := session_of_creature(service, creature_id)) is not None:
        known = directory_of(service).facts(session_id)["policies"]
        return [Policy(name) for name in known[creature_id]]
    return [Policy.LOG, Policy.TRACE]


def get_session_policies(service: TerrariumService, session_id: str) -> list[Policy]:
    """Return best-effort policies for an engine-hosted graph session.

    An unknown session, or one on another machine, gets the baseline.
    """
    here = local_service(service)
    if here is not None:
        try:
            names = session_attach_policies_for(here.engine, session_id)
        except KeyError:
            pass
        else:
            return [Policy(name) for name in names]
    elif is_session_here(service, session_id):
        known = directory_of(service).facts(session_id)["policies"]
        return [Policy(name) for name in known[""]]
    return [Policy.LOG, Policy.OBSERVER, Policy.TRACE]
