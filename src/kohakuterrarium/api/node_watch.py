"""Tells who started the server what becomes of the processes that run creatures."""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.api.auth.accounts.users import get_user_by_id
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.deps import live_nodes
from kohakuterrarium.machines.node.apart.keeper import (
    READY,
    RESTARTING,
    STOPPED,
    NodeStatus,
)
from kohakuterrarium.machines.node.apart.node import ApartNode

LOOK_SECONDS = 2.0
HANGS = "hangs"
ANSWERS = "answers"
# what happened, the status it is read from, and whose creatures; empty without accounts
Tell = Callable[[str, NodeStatus, str], None]


def _news(status: NodeStatus) -> str:
    """What is worth to be said of a process; empty while that is not known yet."""
    if status.hangs:
        return HANGS
    if status.state == READY:
        return ANSWERS
    return status.state if status.state in (RESTARTING, STOPPED) else ""


def _name_of(user_id: int) -> str:
    with connection() as conn:
        user = get_user_by_id(conn, user_id)
    return user.username if user is not None else str(user_id)


async def tell_of_nodes(state: Any, tell: Tell) -> None:
    """Call ``tell`` once each time a process of the app with this ``state`` hangs, starts
    again or stays stopped, and once it answers after that; until it is cancelled."""
    told: dict[int | None, str] = {}
    while True:
        await asyncio.sleep(LOOK_SECONDS)
        nodes = live_nodes(state)
        told = {one: told[one] for one in told.keys() & nodes.keys()}
        for user_id, node in nodes.items():
            if not isinstance(node, ApartNode):
                continue
            status = node.keeper.status
            news = _news(status)
            if not news or news == told.get(user_id, ANSWERS):
                continue
            told[user_id] = news
            whose = (
                "" if user_id is None else await asyncio.to_thread(_name_of, user_id)
            )
            tell(news, status, whose)


__all__ = ["ANSWERS", "HANGS", "RESTARTING", "STOPPED", "tell_of_nodes"]
