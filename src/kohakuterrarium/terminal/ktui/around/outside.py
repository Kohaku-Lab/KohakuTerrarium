"""The REST calls about agents outside KT: those in a session, and those that manage KT."""

import asyncio
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.utils.network.address import named

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.around.kt import Kt


class Outside:
    """For the KT of ``kt``; without an attached session only about the whole KT."""

    def __init__(self, kt: "Kt"):
        self.kt = kt

    @property
    def here(self) -> str:
        """The id of the attached session, else empty."""
        return self.kt.session.session_id if self.kt.session is not None else ""

    async def guests(self, everywhere: bool = False) -> dict[str, Any]:
        """The agents outside KT that were invited (``guests``) and the invitations nobody
        used yet (``invitations``): into this session, and to manage KT (``whole_kt``);
        with ``everywhere`` also the guests of the other open sessions, ``session`` their
        title and ``session_id``.
        ``manageable`` says whether the server lets anybody manage it from outside."""
        guests, invitations = [], []
        if self.here:
            listed = await self.kt.get(f"/api/sessions/{named(self.here)}/guests")
            guests, invitations = [*listed["guests"]], [*listed["invitations"]]
        try:
            managing = await self.kt.get("/api/symbionts")
        except RemoteError as exc:
            # A laboratory host, or a server from before there were any.
            if exc.status not in (404, 409):
                raise
            managing = None
        for one in (managing or {}).get("symbionts", ()):
            if not one["left"]:
                guests.append({**one, "guest_id": one["id"], "whole_kt": True})
        for one in (managing or {}).get("invitations", ()):
            invitations.append({**one, "whole_kt": True})
        if everywhere:
            guests += await self._guests_elsewhere()
        return {
            "guests": guests,
            "invitations": invitations,
            "manageable": managing is not None,
        }

    async def _guests_elsewhere(self) -> list[dict[str, Any]]:
        open_ = await self.kt.get("/api/sessions/active") or []
        others = [s for s in open_ if s["session_id"] != self.here]
        found = await asyncio.gather(
            *(
                self.kt.get(f"/api/sessions/{named(s['session_id'])}/guests")
                for s in others
            ),
            return_exceptions=True,
        )
        return [
            {**guest, "session": one["name"], "session_id": one["session_id"]}
            for one, listed in zip(others, found)
            # one may have ended since
            if not isinstance(listed, BaseException)
            for guest in listed["guests"]
        ]

    async def outside_record(self, symbiont_id: str) -> list[dict[str, Any]]:
        """The newest entries of what one that manages KT heard and did, oldest first; its
        messages count as read."""
        path = f"/api/symbionts/{named(symbiont_id)}"
        entries = (await self.kt.get(f"{path}/timeline", limit=12))["entries"]
        if entries:
            await self.kt.post(f"{path}/read", {"seq": entries[0]["seq"]})
        return entries[::-1]

    async def write_outside(self, symbiont_id: str, text: str) -> None:
        await self.kt.post(
            f"/api/symbionts/{named(symbiont_id)}/messages", {"text": text}
        )

    async def invite_guest(self, privileged: bool) -> dict[str, Any]:
        """A one-time ``code`` and the ``text`` for the agent; the server gives it out only here."""
        return await self.kt.post(
            f"/api/sessions/{named(self.here)}/guests/invitations",
            {"privileged": privileged, "at": await self.kt.url()},
        )

    async def invite_manager(self) -> dict[str, Any]:
        """As :meth:`invite_guest`, for one that manages the whole KT."""
        return await self.kt.post(
            "/api/symbionts/invitations", {"at": await self.kt.url()}
        )

    async def remove_manager(self, guest_id: str) -> None:
        await self.kt.delete(f"/api/symbionts/{named(guest_id)}")

    async def remove_guest(self, guest_id: str, session_id: str = "") -> None:
        """Out of the session ``session_id``, by default the attached one."""
        await self.kt.delete(
            f"/api/sessions/{named(session_id or self.here)}/guests/{named(guest_id)}"
        )
        await self.refresh()

    async def refresh(self) -> None:
        """The creatures of the attached session are read again."""
        if self.kt.session is not None:
            await self.kt.session.refresh_creatures()


__all__ = ["Outside"]
