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
from kohakuterrarium.utils.timing.together import until_next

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


class NodeNews:
    """Calls ``tell`` once each time a process hangs, starts again or stays stopped, and
    once it answers after that; also when all of it happened between two looks."""

    def __init__(self, tell: Tell) -> None:
        self._tell = tell
        # By account: the last news, and the process that answered last.
        self._told: dict[int | None, str] = {}
        self._answers: dict[int | None, int | None] = {}

    async def look(self, nodes: dict[int | None, Any]) -> None:
        """Tell what is new of ``nodes``, by account."""
        for known in (self._told, self._answers):
            for gone in known.keys() - nodes.keys():
                del known[gone]
        for user_id, node in nodes.items():
            if isinstance(node, ApartNode):
                for news in self._new(user_id, node.keeper.status):
                    whose = ""
                    if user_id is not None:
                        whose = await asyncio.to_thread(_name_of, user_id)
                    self._tell(news, node.keeper.status, whose)

    def _new(self, user_id: int | None, status: NodeStatus) -> list[str]:
        news, told = _news(status), self._told.get(user_id, ANSWERS)
        found = [news] if news and news != told else []
        if news == ANSWERS:
            before = self._answers.get(user_id, status.pid)
            self._answers[user_id] = status.pid
            ended = status.crashes or status.left_out
            if not found and before != status.pid and ended:
                found = [RESTARTING, ANSWERS]
        if news:
            self._told[user_id] = news
        return found


async def tell_of_nodes(state: Any, tell: Tell) -> None:
    """Have ``tell`` hear of the processes of the app with this ``state``
    (:class:`NodeNews`), until it is cancelled."""
    news = NodeNews(tell)
    while True:
        await asyncio.sleep(until_next(LOOK_SECONDS))
        await news.look(live_nodes(state))


__all__ = [
    "ANSWERS",
    "HANGS",
    "RESTARTING",
    "STOPPED",
    "NodeNews",
    "tell_of_nodes",
]
