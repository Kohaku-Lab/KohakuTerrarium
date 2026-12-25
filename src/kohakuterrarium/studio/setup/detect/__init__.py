"""Finds what could answer on this computer, without reading any secret."""

import asyncio
from dataclasses import dataclass

from kohakuterrarium.studio.setup.detect.environment import find_keys
from kohakuterrarium.studio.setup.detect.local_servers import find_servers
from kohakuterrarium.studio.setup.detect.logins import find_logins, find_programs
from kohakuterrarium.studio.setup.detect.source import PROGRAM_READY, Source
from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile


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
    ready = [program for program in programs if program.detail in PROGRAM_READY]
    grok_known = any(login.provider == "grok-subscription" for login in logins)
    # Each of these needs a command line program, which a phone cannot install.
    by_program = [
        *([] if grok_known else [Source("grok", "grok-subscription")]),
        *(program for program in programs if program not in ready),
    ]
    other = [
        Source("codex", "codex"),
        Source("openrouter", "openrouter"),
        Source("key"),
        Source("address"),
        *([] if is_mobile_profile() else by_program),
    ]
    return Sources((*logins, *ready, *keys, *servers), tuple(other))


__all__ = ["Source", "Sources", "find_sources"]
