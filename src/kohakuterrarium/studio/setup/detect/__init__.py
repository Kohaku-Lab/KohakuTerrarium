"""Finds what could answer on this computer, without reading any secret."""

import asyncio
from dataclasses import dataclass

from kohakuterrarium.studio.setup.detect.environment import find_keys
from kohakuterrarium.studio.setup.detect.local_servers import find_servers
from kohakuterrarium.studio.setup.detect.logins import find_logins, find_programs
from kohakuterrarium.studio.setup.detect.source import (
    ELSEWHERE,
    PROGRAM_READY,
    Source,
)
from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile


@dataclass(frozen=True)
class Sources:
    """What was found, and the ways that need something from the user first: the
    subscriptions people have, then the others."""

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
    ready = [program for program in programs if program.detail in PROGRAM_READY]
    grok_known = any(login.provider == "grok-subscription" for login in logins)
    other = [
        Source("codex", "codex"),
        *(program for program in programs if program not in ready),
        *([] if grok_known else [_grok()]),
        Source("openrouter", "openrouter"),
        Source("key"),
        Source("address"),
    ]
    return Sources((*logins, *ready, *keys, *servers), tuple(other))


def _grok() -> Source:
    """The login of the Grok CLI, which is made outside KT."""
    return Source(
        "grok",
        "grok-subscription",
        detail=ELSEWHERE if is_mobile_profile() else "detail",
        command="grok login",
        values={"program": "Grok CLI"},
    )


__all__ = ["Source", "Sources", "find_sources"]
