"""The part of KT that runs the caller's creatures: ``/api/node``.

It is a process of its own or a part of this server, by the ``node.process`` setting.
"""

from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.deps import get_node
from kohakuterrarium.api.routing import Router
from kohakuterrarium.machines.node.apart.keeper import READY
from kohakuterrarium.machines.node.apart.node import ApartNode
from kohakuterrarium.machines.node.host import HostNode
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.platform.disk_room import has_no_room

router = Router()


def node_state(node: HostNode | None) -> dict[str, Any]:
    """What a page shows of ``node``; ``since`` is a time of day in seconds.

    One that ``hangs`` is busy for so long that it may never answer again.
    """
    if not isinstance(node, ApartNode):
        return {"separate": False, "state": READY}
    status = node.keeper.status
    return {
        "separate": True,
        "state": status.state,
        "since": round(status.since),
        "crashes": status.crashes,
        "exit_code": status.exit_code,
        "next_try": status.next_try and int(status.next_try),
        "left_out": [Path(path).stem for path in status.left_out],
        "hangs": status.hangs,
    }


def state_now(node: HostNode | None) -> dict[str, Any]:
    """:func:`node_state`, and whether KT can save nothing since its disk is full (blocks)."""
    folders = [config_dir(), *([Path(node.session_dir)] if node is not None else [])]
    return {**node_state(node), "disk_full": any(map(has_no_room, folders))}


async def shown_state(node: HostNode | None) -> dict[str, Any]:
    return await run_in_io_executor(state_now, node)


def _apart(node: HostNode | None = Depends(get_node)) -> ApartNode:
    if not isinstance(node, ApartNode):
        raise HTTPException(409, "The creatures run in the server itself")
    return node


@router.get("")
async def get_state(node: HostNode | None = Depends(get_node)) -> dict[str, Any]:
    """Whether the process that runs the creatures is ready, busy or stopped."""
    return await shown_state(node)


@router.post("/start")
async def start(node: ApartNode = Depends(_apart)) -> dict[str, Any]:
    """Start a stopped process now, before its next try."""
    node.keeper.start()
    return await shown_state(node)


@router.post("/restart")
async def restart(node: ApartNode = Depends(_apart)) -> dict[str, Any]:
    """Close the sessions, and bring them back in a new process."""
    await node.keeper.restart()
    return await shown_state(node)
