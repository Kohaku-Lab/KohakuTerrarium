"""Finds what could answer on this computer, without reading any secret."""

import asyncio
from dataclasses import dataclass

from kohakuterrarium.studio.setup.detect.environment import find_keys
from kohakuterrarium.studio.setup.detect.local_servers import find_servers
from kohakuterrarium.studio.setup.detect.logins import find_logins, find_programs
from kohakuterrarium.studio.setup.detect.source import Source

_READY = ("detail", "unknown")


@dataclass(frozen=True)
class Sources:
    """What was found, and the ways that need something from the user first."""

    found: tuple[Source, ...] = ()
    other: tuple[Source, ...] = ()


async def find_sources() -> Sources:
    """Look everywhere at once; the likeliest source comes first."""
    servers, logins, keys, programs = await asyncio.gather(
        find_servers(),
        asyncio.to_thread(find_logins),
        asyncio.to_thread(find_keys),
        asyncio.to_thread(find_programs),
    )
    servers.sort(key=lambda server: not server.models)
    ready = [program for program in programs if program.detail in _READY]
    grok_known = any(login.provider == "grok-subscription" for login in logins)
    other = [
        Source("codex", "codex"),
        Source("openrouter", "openrouter"),
        Source("key"),
        Source("address"),
        *([] if grok_known else [Source("grok", "grok-subscription")]),
        *(program for program in programs if program not in ready),
    ]
    return Sources((*logins, *ready, *keys, *servers), tuple(other))


__all__ = ["Source", "Sources", "find_sources"]
