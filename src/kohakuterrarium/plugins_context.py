"""High-level plugin context helpers.

Helpers that construct agents and sessions live outside the low-level plugin
protocol to prevent a runtime dependency cycle. Agent classes are resolved
from initialized ``sys.modules`` entries at call time because ``core.agent``
imports this module before defining ``Agent``.
"""

import sys
from typing import Any

from kohakuterrarium.modules.plugin.beside import SpentBeside
from kohakuterrarium.session.attach.service import (
    attach_agent_to_session,
    attach_beside,
)
from kohakuterrarium.session.session import Session as AsyncSession


async def build_agent(context: Any, config: Any, role: str, **how: Any) -> Any:
    """``Agent.build(config, **how)`` for the plugin of ``context``, not started yet.

    The session of the creature keeps a record of the agent, and what it uses counts
    there under the name of the plugin.
    """
    host = context.host_agent
    plugin = context.plugin_name
    agent = await sys.modules["kohakuterrarium.core.agent"].Agent.build(config, **how)
    agent.output_router.add_secondary(SpentBeside(agent, host, plugin))
    attach_beside(agent, host, plugin, role)
    return agent


def spawn_child_agent(
    context: Any,
    config_path_or_dict: str | dict[str, Any],
    role: str = "child",
) -> Any:
    """Build a child agent and attach it to the plugin host's session."""
    host = context._host_agent
    if host is None:
        raise RuntimeError(
            "PluginContext.spawn_child_agent requires a host agent; "
            "cannot spawn before plugin on_load.",
        )
    store = getattr(host, "session_store", None)
    if store is None:
        raise RuntimeError(
            "PluginContext.spawn_child_agent requires the host agent "
            "to have a SessionStore attached.",
        )

    Agent = sys.modules["kohakuterrarium.core.agent"].Agent
    if isinstance(config_path_or_dict, str):
        child = Agent.from_path(config_path_or_dict)
    elif isinstance(config_path_or_dict, dict):
        AgentConfig = sys.modules["kohakuterrarium.core.config.load"].AgentConfig
        cfg = AgentConfig(**config_path_or_dict)
        child = Agent(cfg)
    else:
        raise TypeError(
            "config_path_or_dict must be a str path or AgentConfig dict, "
            f"got {type(config_path_or_dict).__name__}",
        )

    session = AsyncSession(store, agent=host)
    plugin_name = getattr(context, "_plugin_name", "")
    attach_agent_to_session(
        child,
        session,
        role=f"plugin:{plugin_name}/{role}",
        attached_by=f"plugin:{plugin_name}",
        opens=False,
    )
    return child
