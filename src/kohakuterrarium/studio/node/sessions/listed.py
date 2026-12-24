"""The row that a running session has in the lists of saved sessions."""

import asyncio

from kohakuterrarium.studio.sessions import index_hooks


async def show_in_lists(graph_id: str) -> None:
    """Write the row of a session now instead of with its next event."""
    hook = index_hooks.registry().get(graph_id)
    if hook is not None:
        await asyncio.to_thread(hook.flush)


__all__ = ["show_in_lists"]
