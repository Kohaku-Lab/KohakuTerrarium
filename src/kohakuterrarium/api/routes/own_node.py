"""The part of KT that runs the caller's creatures: ``/api/node``.

It is a process of its own or a part of this server, by the ``node.process`` setting.
"""

from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException, Request

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.dependencies import get_optional_user, may_change_host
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
        return {"separate": False, "state": READY, **_old_code(node)}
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
        **_old_code(node),
    }


def _old_code(node: HostNode | None) -> dict[str, Any]:
    """The updated packages whose former code the creatures still run, if any."""
    found = None if node is None else node.old_code
    return {"old_code": asdict(found)} if found else {}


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


@router.get("/losses")
async def losses(
    request: Request, node: HostNode | None = Depends(get_node)
) -> list[dict[str, Any]]:
    """What a restart of the creatures ends for good; their sessions come back.

    Each row has a ``kind``, the ``creature`` and the ``name`` of what ends.
    """
    return [] if node is None else await request.app.state.new_code.losses(node)


@router.post("/restart")
async def restart(
    request: Request,
    node: HostNode | None = Depends(get_node),
    user: User | None = Depends(get_optional_user),
    is_operator: bool = Depends(may_change_host),
) -> dict[str, Any]:
    """Close the sessions, and bring them back in a new process.

    Where the creatures run in the server, those of all accounts start again.
    """
    if node is None:
        raise HTTPException(409, "The creatures run in the server itself")
    if not isinstance(node, ApartNode) and not is_operator:
        raise HTTPException(403, "This restarts the creatures of all accounts")
    await request.app.state.new_code.restart(node)
    # The server may have made another one.
    return await shown_state(get_node(request, user))
