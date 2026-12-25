"""The row that a running session has in the lists of saved sessions."""

import asyncio
from typing import Any

from kohakuterrarium.studio.sessions import index_hooks
from kohakuterrarium.terrarium.session.observers import announce_change


async def show_in_lists(engine: Any, graph_id: str) -> None:
    """Write the row of a session now, on every machine, instead of with its next event."""
    announce_change(engine, graph_id)
    hook = index_hooks.registry().get(graph_id)
    if hook is not None:
        await asyncio.to_thread(hook.flush)


__all__ = ["show_in_lists"]
