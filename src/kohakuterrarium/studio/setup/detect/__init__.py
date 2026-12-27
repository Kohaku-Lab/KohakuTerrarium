"""Finds what could answer on this computer, without reading any secret."""

import asyncio
from dataclasses import dataclass

from kohakuterrarium.llm.profiles.api_keys import stored_key
from kohakuterrarium.studio.setup.detect.environment import find_keys
from kohakuterrarium.studio.setup.detect.local_servers import find_servers
from kohakuterrarium.studio.setup.detect.logins import find_logins, find_programs
from kohakuterrarium.studio.setup.detect.source import (
    PROGRAM_READY,
    Source,
)
from kohakuterrarium.utils.config_dir import config_path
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
    waiting = [program for program in programs if program not in ready]
    other = _ways(waiting, grok=not grok_known)
    return Sources((*logins, *ready, *keys, *servers), other)


def known_sources() -> Sources:
    """The ways there always are, before anything was looked for."""
    return Sources(other=_ways(find_programs(ask=False)))


def _ways(programs: list[Source], *, grok: bool = True) -> tuple[Source, ...]:
    return (
        _account("codex", signed_in=(config_path() / "codex-auth.json").is_file()),
        *programs,
        *([_grok()] if grok and not is_mobile_profile() else []),
        _account("openrouter", signed_in=bool(stored_key("openrouter"))),
        Source("key"),
        Source("address"),
    )


def _account(name: str, *, signed_in: bool) -> Source:
    """An account that is signed in to in the browser; says when KT has it already."""
    return Source(name, name, detail="signed_in" if signed_in else "detail")


def _grok() -> Source:
    """The login of the Grok CLI, which is made outside KT."""
    return Source(
        "grok",
        "grok-subscription",
        command="grok login",
        values={"program": "Grok CLI"},
    )


__all__ = ["Source", "Sources", "find_sources", "known_sources"]
