"""Give a resumed agent the system prompt its current runtime builds."""

from typing import Any

from kohakuterrarium.core.agent.history.selection import restore_prompt_edits


def with_system_prompt(messages: list[dict], built: Any) -> list[dict]:
    """``messages`` led by the rebuilt agent's prompt when they carry none."""
    if built is None or any(
        isinstance(message, dict) and message.get("role") == "system"
        for message in messages
    ):
        return messages
    return [{"role": "system", "content": built.content}, *messages]


def rebuild_system_prompt(agent: Any, store: Any) -> None:
    """Replace the saved prompt text with the current one plus the owner's edits.

    Requires skills, tools and plugins to be in their resumed state already.
    """
    restore_prompt_edits(agent, store)
    agent.refresh_system_prompt()
