"""A question of another session, answered in the one on screen.

That of a session whose machine is away: nothing of it runs, so the question comes from the copy
that the server has, and the server holds the answer until the machine is back. And that of a
creature which is made in Studio, whose conversation belongs to the page.
"""

import time
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.modules.output.widgets.legacy import legacy_event_from_widget
from kohakuterrarium.terminal.ktui.asked.card import unsent
from kohakuterrarium.terminal.ktui.asked.managers import Asker
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.asked.elsewhere import Asked
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

# How many pages of a history a question is looked for in.
PAGES = 50


class FarDesk:
    """Takes the answer to the question ``asked`` of the session ``session``.

    ``away_at`` is its machine while that is away, ``then`` what comes after the answer.
    """

    def __init__(self, shell: "KtuiShell", asked: "Asked", session: str) -> None:
        self.shell = shell
        self.away_at = asked.away_at
        self.then = "" if asked.away_at else asked.then
        self._creature = asked.creature
        self.path = (
            f"/api/sessions/{quote(session, safe='')}"
            f"/creatures/{quote(asked.creature, safe='')}"
        )

    def submit_reply_with_status(self, reply: UIReply) -> tuple[bool, str]:
        self.shell.engine.session.spawn(self._send(reply))
        return True, "sent"

    async def _send(self, reply: UIReply) -> None:
        values = dict(reply.values or {})
        frame = {
            "type": "ui_reply",
            "event_id": reply.event_id,
            "action_id": reply.action_id,
            "values": values,
            "target": self._creature,
            "ts": time.time(),
        }
        shell = self.shell
        try:
            await shell.engine.session.post_surely(
                f"{self.path}/input/answers", {"answers": [frame]}, unsent(values)
            )
        except RemoteError as exc:
            shell.app.notify(one_line(exc.detail, 120), "error")
            if text := unsent(values):
                said = say("not sent: {text}", text=text)
                shell.focused.view.render("notice", said, "warning", None)
            return
        shell.interactions.answered(reply.event_id, reply.action_id, values)

    async def question(self, question_id: str) -> OutputEvent | None:
        """The question as its creature put it; None when the copy does not have it."""
        params: dict[str, Any] = {"limit": 200, "shared_paths": True}
        for _ in range(PAGES):
            body = await self.shell.engine.session.get(f"{self.path}/history", **params)
            for event in body.get("events") or ():
                if (
                    event.get("type") == "widget"
                    and event.get("widget_id") == question_id
                ):
                    return legacy_event_from_widget(
                        OutputEvent(
                            type="widget",
                            id=question_id,
                            interactive=True,
                            payload={
                                "renderer": event.get("renderer"),
                                "spec": event.get("spec"),
                            },
                        )
                    )
            page = body.get("history_page") or {}
            if not page.get("has_older"):
                return None
            params["before"] = page["before"]
        return None


async def ask_here(shell: "KtuiShell", asked: "Asked", session: str) -> bool:
    """Put the question into the queue of this ktui, and open it; False when the
    ``session`` does not have it."""
    queue, desk = shell.interactions, FarDesk(shell, asked, session)
    if queue.find(asked.id) is None:
        try:
            event = await desk.question(asked.id)
        except RemoteError as exc:
            shell.app.notify(one_line(exc.detail, 120), "error")
            return True
        if event is None:
            return False
        event.payload |= {"asked_at": asked.asked_at, "wait": asked.waits}
        queue.add(event, desk, Asker(shell, asked.speaker))
    queue.open(queue.find(asked.id))
    return True


__all__ = ["FarDesk", "ask_here"]
