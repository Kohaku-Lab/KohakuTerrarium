"""Checks for a session recorded in an engine and resumed as a lone agent."""

from typing import Any


def assert_same_history(agent: Any, saved: list[dict]) -> list[dict]:
    """The history is the saved one, and the lone agent has its own prompt; returns it."""
    messages = agent.controller.conversation.to_messages()
    assert messages[0]["role"] == saved[0]["role"] == "system"
    assert messages[1:] == saved[1:]
    # Drives belong to the engine, which this agent does not run in.
    assert "## Drive runtime" not in agent.get_system_prompt()
    return messages
