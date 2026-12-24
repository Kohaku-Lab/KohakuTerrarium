"""What an agent is called."""

from typing import Any


def shown_name(agent: Any) -> str:
    """What the agent is called; ``config.name`` is what its records are kept under."""
    executor = getattr(agent, "executor", None)
    return getattr(executor, "_agent_name", "") or agent.config.name


__all__ = ["shown_name"]
