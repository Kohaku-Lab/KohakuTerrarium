"""Smaller stand-ins for a session in a KT server (``remote_proxies.py`` holds the agent and the
engine): the trigger list, tool widgets' messages
and state, ``<ui>`` block state, a channel, and the modules routes.
"""

from functools import partial
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.channel import generate_message_id
from kohakuterrarium.session.store.records.rooms import DECISION
from kohakuterrarium.terminal.ktui.format import said_at
from kohakuterrarium.terminal.ktui.remote.line import TRY_SECONDS
from kohakuterrarium.terrarium.service.dto import SentToChannel
from kohakuterrarium.utils.network.address import named

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.remote.session import RemoteSession
    from kohakuterrarium.terminal.ktui.remote.proxies import RemoteAgent


class RemoteTriggers:
    """What wakes the creature, as the server lists it, in ``rows``."""

    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def load(self, rows: list[dict[str, Any]]) -> None:
        self.rows = list(rows)


class RemoteWidgets:
    """A tool widget's messages and state, sent to the widget service in the server."""

    def __init__(self, agent: "RemoteAgent"):
        self.agent = agent

    def submit_message(self, msg: Any) -> str:
        self.agent.session.send_frame(
            {
                "type": "widget_msg",
                "event_id": msg.widget_id,
                "name": msg.name,
                "data": dict(msg.data or {}),
                "origin": msg.origin,
                "target": self.agent.config.name,
            }
        )
        return "sent"

    def submit_state(self, widget_id: str, state: dict, source: Any = None) -> str:
        self.agent.session.send_frame(
            {
                "type": "widget_state",
                "event_id": widget_id,
                "state": dict(state),
                "target": self.agent.config.name,
            }
        )
        return "sent"


class RemoteInlineStates:
    """``<ui>`` block state, kept here and saved in the server (as the web does)."""

    def __init__(self, agent: "RemoteAgent"):
        self.agent = agent
        self.saved: dict[tuple, dict] = {}

    def get(self, turn: int, branch: int, block: str) -> dict | None:
        return self.saved.get((turn, branch, block))

    def submit(self, turn: int, branch: int, block: str, state: dict) -> str:
        self.saved[(turn, branch, block)] = dict(state)
        self.agent.session.send_frame(
            {
                "type": "inline_ui_state",
                "ui_turn": turn,
                "ui_branch": branch,
                "block": block,
                "state": dict(state),
                "target": self.agent.config.name,
            }
        )
        return "accepted"


class RemoteChannel:
    def __init__(self, session: "RemoteSession", name: str, history: list):
        self.session = session
        self.name = name
        self.history = [
            SimpleNamespace(
                sender=str(m.get("sender", "")),
                sender_id=m.get("sender_id"),
                content=m.get("content", ""),
                message_id=str(m.get("message_id", "") or ""),
                timestamp=said_at(m),
                quote=m.get("quote"),
                model=m.get("model"),
                metadata={DECISION: m.get("decided")},
            )
            for m in history
            if isinstance(m, dict)
        ]

    async def send(self, message: Any) -> SentToChannel:
        """Send a message; the answer names the machines that do not have it."""
        session, name = self.session, named(self.name)
        path = (
            f"/api/sessions/topology/{named(session.session_id)}/channels/{name}/send"
        )
        body = {
            "content": message.content,
            "sender": message.sender,
            "message_id": generate_message_id(),
        }
        if message.reply_to:
            body["reply_to"] = message.reply_to
        with session.outbox.beside(str(message.content)):
            async with session.posting:
                answer = await session.surely(
                    partial(session.post, path, body, TRY_SECONDS)
                )
        return SentToChannel.from_dict(answer or {})


class RemoteServers:
    """:class:`ServersOf` for a creature of a session in a server."""

    def __init__(self, session: "RemoteSession", cid: str):
        self._session = session
        self._base = (
            f"/api/sessions/{named(session.session_id)}/creatures/{named(cid)}/mcp"
        )

    def _path(self, name: str) -> str:
        return f"{self._base}/{named(name)}"

    async def choices(self) -> dict[str, Any]:
        return await self._session.get(self._base)

    async def put(self, servers: list[dict[str, Any]], whose: str) -> dict:
        body = {"servers": servers, "whose": whose}
        return await self._session.post(self._base, body)

    async def take(self, name: str, whose: str) -> dict:
        return await self._session.delete(f"{self._path(name)}?whose={whose}")

    async def move(self, name: str, whose: str, to: str) -> dict:
        return await self._session.put(self._path(name), {"whose": whose, "to": to})


class RemoteModules:
    """A creature's modules (list, options, toggle), and whether it asks, through the server's routes."""

    def __init__(self, session: "RemoteSession"):
        self.session = session

    def _path(self, cid: str, tail: str = "") -> str:
        base = f"/api/sessions/{named(self.session.session_id)}/creatures/{named(cid)}/modules"
        return f"{base}/{tail}" if tail else base

    async def list_modules(self, cid: str) -> list[dict]:
        body = await self.session.get(self._path(cid))
        return list((body or {}).get("modules") or [])

    async def get_module_options(self, cid: str, kind: str, name: str) -> dict:
        return await self.session.get(self._path(cid, f"{kind}/{name}/options")) or {}

    async def set_module_options(
        self, cid: str, kind: str, name: str, values: dict
    ) -> dict:
        path = self._path(cid, f"{kind}/{name}/options")
        return await self.session.put(path, {"values": values}) or {}

    async def toggle_module(
        self, cid: str, kind: str, name: str, enabled: bool | None = None
    ) -> dict:
        path = self._path(cid, f"{kind}/{name}/toggle")
        return await self.session.post(path, {"enabled": enabled}) or {}

    def servers_of(self, cid: str) -> "RemoteServers":
        """For whom the MCP servers of a creature are."""
        return RemoteServers(self.session, cid)

    def _asking(self, cid: str) -> str:
        return f"/api/sessions/{named(self.session.session_id)}/creatures/{named(cid)}/asking"

    async def asking(self, cid: str) -> dict:
        """Whether it asks before it changes something, and whose choice that is."""
        return await self.session.get(self._asking(cid))

    async def choose_asking(self, cid: str, choice: str) -> dict:
        return await self.session.put(self._asking(cid), {"choice": choice})

    async def ask_as_before(self, cid: str, question: str) -> dict:
        """Take back the "never ask again" said on ``question``."""
        path = f"{self._asking(cid)}/as-before"
        return await self.session.post(path, {"question": question})

    def _pictures(self, cid: str) -> str:
        return f"/api/sessions/{named(self.session.session_id)}/creatures/{named(cid)}/pictures"

    async def pictures(self, cid: str) -> dict:
        """Which model draws for it, and whose choice that is."""
        return await self.session.get(self._pictures(cid))

    async def choose_pictures(self, cid: str, changes: dict[str, Any]) -> dict:
        return await self.session.put(self._pictures(cid), changes)

    async def picture_settings(self) -> dict:
        """The setting for every creature, with every picture model there is."""
        return await self.session.get("/api/settings/pictures")

    def _triggers(self, cid: str, name: str = "") -> str:
        base = f"/api/sessions/{named(self.session.session_id)}/creatures/{named(cid)}/triggers"
        return f"{base}/{named(name)}" if name else base

    async def set_check(
        self, cid: str, when: dict[str, Any], prompt: str, name: str = ""
    ) -> dict:
        """A new timed check, or another time or text for the one called ``name``."""
        send = self.session.put if name else self.session.post
        return await send(self._triggers(cid, name), {**when, "prompt": prompt})

    async def drop_check(self, cid: str, name: str) -> dict:
        return await self.session.delete(self._triggers(cid, name))
