"""What agents outside KT that manage the whole KT ask the user, beside an attached session.

They sit in no session, so their questions are read from the server and stand in the same
queue as those of the creatures, under their own name.
"""

import asyncio
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.ktui.format import one_line
from kohakuterrarium.builtins.ktui.remote_errors import RemoteError
from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.remote import RemoteSession
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

logger = get_logger(__name__)

LOOKS_EVERY = 5.0


class _Asker:
    """One of them where the queue expects the view of a creature: it has no conversation
    here, so what is told of it goes into the one on screen."""

    def __init__(self, shell: "KtuiShell", name: str) -> None:
        self.shell = shell
        self.name = name

    @property
    def creature_id(self) -> str:
        """Files are read through a creature on screen: the server gives any of them."""
        return self.shell.focused.view.creature_id

    @property
    def media(self) -> Any:
        return self.shell.focused.view.media

    def job(self, _job_id: str) -> None:
        return None

    def render(self, *what: Any) -> None:
        self.shell.focused.view.render(*what)


class _Desk:
    """Takes the answers to what one of them asks."""

    def __init__(self, managers: "Managers", manager_id: str) -> None:
        self._managers = managers
        self._id = manager_id

    def submit_reply_with_status(self, reply: UIReply) -> tuple[bool, str]:
        self._managers.send(self._id, reply)
        return True, "sent"


class Managers:
    def __init__(self, shell: "KtuiShell", session: "RemoteSession") -> None:
        self.shell = shell
        self.session = session
        self._askers: dict[str, tuple[_Asker, _Desk]] = {}
        # Answered here: a list read just before may still have them.
        self._answered: set[str] = set()

    async def follow(self) -> None:
        """Look for questions until it is cancelled."""
        await self.shell.mounted.wait()
        while True:
            try:
                self._show((await self.session.get("/api/symbionts"))["symbionts"])
            except RemoteError as exc:
                logger.debug("managers not read", error=str(exc))
            await asyncio.sleep(LOOKS_EVERY)

    def _show(self, managers: list[dict[str, Any]]) -> None:
        for one in managers:
            asked = {
                entry["id"]: entry
                for entry in one.get("questions") or ()
                if entry["id"] not in self._answered
            }
            if asked or one["id"] in self._askers:
                self._hold(one, asked)
        for gone in self._askers.keys() - {one["id"] for one in managers}:
            self._hold({"id": gone, "left": True}, {})

    def _hold(self, one: dict[str, Any], asked: dict[str, dict]) -> None:
        manager_id, queue = one["id"], self.shell.interactions
        if manager_id not in self._askers:
            asker = _Asker(self.shell, one["name"])
            self._askers[manager_id] = asker, _Desk(self, manager_id)
        asker, desk = self._askers[manager_id]
        if one["left"]:
            for pending in [p for p in queue.items if p.view is asker]:
                queue.supersede(pending.id, "cancelled")
        events = [
            OutputEvent(
                type=entry["type"],
                interactive=True,
                id=question_id,
                payload={**entry["spec"], "asked_at": entry["at"]},
            )
            for question_id, entry in asked.items()
        ]
        queue.hold(asker, desk, events)

    def send(self, manager_id: str, reply: UIReply) -> None:
        self._answered.add(reply.event_id)
        self.session.spawn(self._send(manager_id, reply))

    async def _send(self, manager_id: str, reply: UIReply) -> None:
        values = dict(reply.values or {})
        path = f"/api/symbionts/{manager_id}/questions/{reply.event_id}"
        try:
            await self.session.post(path, {"action": reply.action_id, "values": values})
        except RemoteError as exc:
            self._answered.discard(reply.event_id)
            self.shell.app.notify(one_line(exc.detail, 120), "error")
            if text := values.get("text"):
                said = say("not sent: {text}", text=text)
                self.shell.focused.view.render("notice", said, "warning", None)
            return
        self.shell.interactions.answered(reply.event_id, reply.action_id, values)


__all__ = ["LOOKS_EVERY", "Managers"]
