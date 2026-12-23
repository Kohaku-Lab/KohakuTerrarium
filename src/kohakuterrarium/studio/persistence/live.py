"""Ask the node that writes to this machine's session folder about running sessions.

A saved session is read from its file. A running one is asked of its node, whose
open store alone knows the latest. Nodes on other machines write elsewhere; of
their sessions this machine has mirrored files.
"""

from typing import Any

from kohakuterrarium.studio.node import operations
from kohakuterrarium.studio.node.sessions.open_store import SessionNotLiveError

operations.load()


def files_node(service: Any) -> str | None:
    """The node that writes to this machine's session folder, if there is one."""
    return getattr(service, "files_node", None)


async def ask_live(service: Any, operation: str, name: str, **args: Any) -> Any:
    """Run a ``sessions.*`` operation on the running session ``name``.

    Raises :class:`SessionNotLiveError` when it is not running here; its file is
    then complete.
    """
    node = files_node(service)
    if node is None:
        raise SessionNotLiveError(f"Session is not running: {name}")
    return await service.node_call(operation, {"name": name, **args}, node=node)


async def live_facts(service: Any) -> dict[str, dict[str, Any]]:
    """``sessions.live_facts`` of that node; nothing when there is none."""
    node = files_node(service)
    if node is None:
        return {}
    return await service.node_call("sessions.live_facts", node=node)


__all__ = ["SessionNotLiveError", "ask_live", "files_node", "live_facts"]
