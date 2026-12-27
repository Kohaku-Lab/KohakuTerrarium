"""Expose mutable and read-only state from live creature agents.

This module covers scratchpads, triggers, environment views, system prompts,
working directories, and tool options.
"""

import os
from typing import Any

from kohakuterrarium.core.agent.tools.options import agent_tool_inventory
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.studio.node.find import find_creature
from kohakuterrarium.core.memory.as_user import agent_patch_scratchpad
from kohakuterrarium.terrarium.creature.modules import agent_native_tool_inventory
from kohakuterrarium.terrarium.creature.ops import agent_triggers
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.studio._runtime import as_engine

# Environment responses omit names that commonly carry credentials or secrets.
_ENV_REDACT_SUBSTRINGS = (
    "secret",
    "key",
    "token",
    "password",
    "pass",
    "private",
    "auth",
    "credential",
)


def _redacted_env() -> dict[str, str]:
    """Return os.environ with credentials filtered."""
    out: dict[str, str] = {}
    for k, v in os.environ.items():
        lk = k.lower()
        if any(sub in lk for sub in _ENV_REDACT_SUBSTRINGS):
            continue
        out[k] = v
    return out


def _get_agent(engine: Terrarium, session_id: str, creature_id: str) -> Any:
    return find_creature(engine, session_id, creature_id).agent


def _agent_working_dir(agent: Any) -> str:
    """Resolve a creature's working directory.

    The working directory is owned by the workspace helper, or by
    ``agent.executor._working_dir`` — never by a bare
    ``agent._working_dir`` attribute (``Agent`` never sets one). Both
    ``get_env`` and ``get_working_dir`` route through this helper so
    they can never report different paths for the same creature.
    """
    if hands_of(agent) is not None:
        return agent.told_folder
    ws = getattr(agent, "workspace", None)
    if ws is None:
        return str(getattr(agent.executor, "_working_dir", ""))
    return ws.get()


def get_scratchpad(
    service: "TerrariumService", session_id: str, creature_id: str
) -> dict[str, str]:
    engine = as_engine(service)
    return _get_agent(engine, session_id, creature_id).scratchpad.to_dict()


def patch_scratchpad(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    updates: dict[str, str | None],
) -> dict[str, str]:
    engine = as_engine(service)
    agent = _get_agent(engine, session_id, creature_id)
    return agent_patch_scratchpad(agent, updates)


def list_triggers(
    service: "TerrariumService", session_id: str, creature_id: str
) -> list[dict[str, Any]]:
    engine = as_engine(service)
    agent = _get_agent(engine, session_id, creature_id)
    return agent_triggers(agent)


def get_env(
    service: "TerrariumService", session_id: str, creature_id: str
) -> dict[str, Any]:
    engine = as_engine(service)
    agent = _get_agent(engine, session_id, creature_id)
    pwd = _agent_working_dir(agent) or os.getcwd()
    is_here = hands_of(agent) is None
    return {"pwd": str(pwd), "env": _redacted_env() if is_here else {}}


def get_system_prompt(
    service: "TerrariumService", session_id: str, creature_id: str
) -> dict[str, str]:
    engine = as_engine(service)
    return {"text": _get_agent(engine, session_id, creature_id).get_system_prompt()}


def get_working_dir(
    service: "TerrariumService", session_id: str, creature_id: str
) -> str:
    engine = as_engine(service)
    agent = _get_agent(engine, session_id, creature_id)
    return _agent_working_dir(agent)


def set_working_dir(
    service: "TerrariumService", session_id: str, creature_id: str, new_path: str
) -> str:
    engine = as_engine(service)
    agent = _get_agent(engine, session_id, creature_id)
    ws = getattr(agent, "workspace", None)
    if ws is None:
        raise RuntimeError(f"Creature {creature_id!r} has no workspace helper")
    return ws.set(new_path)


def native_tool_inventory(
    service: "TerrariumService", session_id: str, creature_id: str
) -> list[dict]:
    engine = as_engine(service)
    return agent_native_tool_inventory(_get_agent(engine, session_id, creature_id))


def get_native_tool_options(
    service: "TerrariumService", session_id: str, creature_id: str
) -> dict[str, dict]:
    engine = as_engine(service)
    agent = _get_agent(engine, session_id, creature_id)
    helper = getattr(agent, "native_tool_options", None)
    if helper is None:
        return {}
    return helper.list()


def set_native_tool_options(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    tool: str,
    values: dict[str, Any],
) -> dict:
    engine = as_engine(service)
    agent = _get_agent(engine, session_id, creature_id)
    helper = getattr(agent, "native_tool_options", None)
    if helper is None:
        raise ValueError(f"Creature {creature_id!r} has no native_tool_options helper")
    return helper.set(tool, values or {})


def tool_inventory(
    service: "TerrariumService", session_id: str, creature_id: str
) -> list[dict]:
    engine = as_engine(service)
    agent = _get_agent(engine, session_id, creature_id)
    return agent_tool_inventory(agent)


def set_tool_options(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    tool: str,
    values: dict[str, Any],
) -> dict:
    engine = as_engine(service)
    agent = _get_agent(engine, session_id, creature_id)
    helper = getattr(agent, "tool_options", None)
    if helper is None:
        raise ValueError(f"Creature {creature_id!r} has no tool_options helper")
    return helper.set(tool, values or {})
