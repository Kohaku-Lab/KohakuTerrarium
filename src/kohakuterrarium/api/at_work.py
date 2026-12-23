"""Whether a session on this computer still works, for whoever wants to end the server."""

from typing import Any

from kohakuterrarium.api.deps import awake_services
from kohakuterrarium.studio.node.sessions.here import ask_here, runs_here


async def sessions_at_work(state: Any) -> bool:
    """Whether a creature of any account is in a turn or has a job that runs."""
    for service in awake_services(state):
        if runs_here(service) and await ask_here(service, "sessions.at_work"):
            return True
    return False


__all__ = ["sessions_at_work"]
