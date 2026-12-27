"""The ``files.watch`` stream: changes in the working folder of a creature.

Frames are ``ready``, ``change`` with a batch of entries (relative path, absolute
path and action), and ``error``.
"""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.studio.node.at_place.streams import carry
from kohakuterrarium.terrarium.service.node.registry import node_stream
from kohakuterrarium.terrarium.service.node.stream import NodePort
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.limits import is_open
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_ACTION_MAP = {1: "added", 2: "modified", 3: "deleted"}
# Generated folders; hidden ones are left out as well.
_GENERATED = frozenset({"node_modules", "__pycache__", "venv"})


def _batch(root: Path, changes: Any) -> list[dict[str, str]]:
    """The changes a workspace view shows, without files closed to the caller."""
    batch = []
    for action, path in changes:
        relative = Path(path).relative_to(root)
        if any(p.startswith(".") or p in _GENERATED for p in relative.parts):
            continue
        if not is_open(path):
            continue
        batch.append(
            {
                "path": str(relative),
                "abs_path": path,
                "action": _ACTION_MAP.get(action, "unknown"),
            }
        )
    return batch


async def watch_directory(root: str, port: NodePort) -> None:
    """Send the visible changes under ``root`` until cancelled."""
    try:
        from watchfiles import awatch
    except ImportError:
        await port.send({"type": "error", "text": "watchfiles not installed"})
        return
    root_path = Path(root)
    if not root_path.is_dir():
        await port.send({"type": "error", "text": f"Not a directory: {root}"})
        return
    logger.info("File watcher starting", root=root)
    await port.send({"type": "ready", "root": root})
    async for changes in awatch(root, recursive=True, step=1000):
        batch = await asyncio.to_thread(_batch, root_path, changes)
        if batch:
            await port.send({"type": "change", "changes": batch})


@node_stream("files.watch")
async def watch_files(
    service: LocalTerrariumService, port: NodePort, *, creature_id: str
) -> None:
    """Watch the working folder of ``creature_id``; the setup names it as ``root``."""
    agent = service.engine.get_creature(creature_id).agent
    if hands := hands_of(agent):
        port.ready({"root": hands.folder}, takes_input=False)
        await carry(hands, port, "watch", both_ways=False)
        return
    root = getattr(agent, "_working_dir", None) or getattr(
        getattr(agent, "executor", None), "_working_dir", None
    )
    if not root:
        raise WorkspaceFileError("missing", "Agent has no working directory")
    if not await asyncio.to_thread(is_open, root):
        raise WorkspaceFileError("denied", "The working directory is not available")
    port.ready({"root": str(root)}, takes_input=False)
    await watch_directory(str(root), port)


__all__ = ["watch_directory", "watch_files"]
