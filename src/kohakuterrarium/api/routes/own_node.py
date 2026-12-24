"""The part of KT that runs the caller's creatures: ``/api/node``.

It is a process of its own or a part of this server, by the ``node.process`` setting.
"""

from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException

from kohakuterrarium.api.deps import get_node
from kohakuterrarium.api.routing import Router
from kohakuterrarium.laboratory.node.apart.keeper import READY
from kohakuterrarium.laboratory.node.apart.node import ApartNode
from kohakuterrarium.laboratory.node.host import HostNode

router = Router()


def node_state(node: HostNode | None) -> dict[str, Any]:
    """What a page shows of ``node``; ``since`` is a time of day in seconds."""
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
    }


def _apart(node: HostNode | None = Depends(get_node)) -> ApartNode:
    if not isinstance(node, ApartNode):
        raise HTTPException(409, "The creatures run in the server itself")
    return node


@router.get("")
async def get_state(node: HostNode | None = Depends(get_node)) -> dict[str, Any]:
    """Whether the process that runs the creatures is ready, busy or stopped."""
    return node_state(node)


@router.post("/start")
async def start(node: ApartNode = Depends(_apart)) -> dict[str, Any]:
    """Start a stopped process now, before its next try."""
    node.keeper.start()
    return node_state(node)


@router.post("/restart")
async def restart(node: ApartNode = Depends(_apart)) -> dict[str, Any]:
    """Close the sessions, and bring them back in a new process."""
    await node.keeper.restart()
    return node_state(node)
