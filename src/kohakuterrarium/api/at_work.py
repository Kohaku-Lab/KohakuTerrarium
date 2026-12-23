"""Whether a session on this computer still works, for whoever wants to end the server."""

import asyncio
from typing import Any

from kohakuterrarium.api.deps import awake_services
from kohakuterrarium.studio.node.sessions.here import ask_here, runs_here


async def names_at_work(state: Any) -> list[str]:
    """The creatures of all accounts that are in a turn or have a job that runs."""
    asked = [
        ask_here(service, "sessions.at_work")
        for service in awake_services(state)
        if runs_here(service)
    ]
    return [name for names in await asyncio.gather(*asked) for name in names]


async def sessions_at_work(state: Any) -> bool:
    """Whether a creature of any account is in a turn or has a job that runs."""
    return bool(await names_at_work(state))


__all__ = ["names_at_work", "sessions_at_work"]
