"""The programs of a machine that can work in a team: its own Claude Code, Codex, Antigravity."""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.studio.setup import as_creature
from kohakuterrarium.terrarium.service.node.registry import node_op


@node_op("programs.look")
async def look(service: Any, *, lang: str = "en") -> list[dict[str, Any]]:
    """Every program with its state here."""
    return await asyncio.to_thread(as_creature.look, lang)


@node_op("programs.prepare", job=True)
async def prepare(
    service: Any,
    *,
    program: str,
    progress: Callable[..., None],
    lang: str = "en",
    may_install: bool = True,
) -> dict[str, Any]:
    """Install and check what a creature of ``program`` needs; its models, or a ``problem``.
    It has no steps to tell ``progress`` about."""
    return await as_creature.prepared_view(program, lang, may_install=may_install)
