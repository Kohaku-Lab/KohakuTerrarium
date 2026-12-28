"""What an agent is called."""

from typing import Any


def shown_name(agent: Any) -> str:
    """What the agent is called; ``config.name`` is what its records are kept under."""
    executor = getattr(agent, "executor", None)
    return getattr(executor, "_agent_name", "") or agent.config.name


def created_name(agent: Any) -> str:
    """The name the agent's creature was created with; neither a rename nor a second
    creature of that name in its session changes it."""
    own = getattr(agent, "created_name", "")
    return own or getattr(getattr(agent, "config", None), "name", "") or ""


__all__ = ["created_name", "shown_name"]
