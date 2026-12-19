"""Restore a session's skill toggles from its saved scratchpad."""

from typing import Any

from kohakuterrarium.skills.registry import SCRATCHPAD_ENABLED_KEY


def restore_skill_toggles(agent: Any, saved_pad: dict[str, str]) -> None:
    """Replay saved toggles onto the rebuilt registry.

    Requires the saved scratchpad to be back in ``agent.session`` already.
    """
    skills = getattr(agent, "skills", None)
    if skills is None or SCRATCHPAD_ENABLED_KEY not in saved_pad:
        return
    skills.set_scratchpad(agent.session.scratchpad)
