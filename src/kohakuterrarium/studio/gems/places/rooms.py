"""The channels and creatures of the session a Gems lives in, as places it writes to."""

import asyncio
import json
from collections.abc import Callable
from typing import Any

from kohakuterrarium.core.channel import plain_text
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session.history.speaker import USER_NAMES
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.gems.places.asked import (
    ASKED_CHARS,
    answered,
    note_room,
)
from kohakuterrarium.studio.gems.record.model import GemState
from kohakuterrarium.studio.gems.talk.ways import ANSWERS
from kohakuterrarium.studio.manage.caller import Outcome
from kohakuterrarium.studio.manage.look import cut
from kohakuterrarium.studio.manage.targets import session_name
from kohakuterrarium.terrarium.attention.asked import is_asked
from kohakuterrarium.terrarium.attention.own_ways import OwnWays
from kohakuterrarium.terrarium.creature.naming import (
    find_called,
    graph_members,
    record_key,
)
from kohakuterrarium.terrarium.tools.context import (
    GroupToolError,
    resolve_group_context,
)
from kohakuterrarium.terrarium.tools.permission import sendable_channels
from kohakuterrarium.terrarium.tools.send import GroupSendTool, SendChannelTool

ONLY_WORDS = "{to} takes 'text' and, in a channel, 'reply_to' with the id of a message"


class OwnRooms:
    """What ``kt_send`` reaches in the own session, and who asked there in vain.

    ``taken`` tells whether a chat place has an address; ``changed`` is called when
    somebody has asked and got no answer.
    """

    def __init__(
        self,
        service: Any,
        state: GemState,
        taken: Callable[[str], bool],
        changed: Callable[[], None],
    ) -> None:
        self._service = service
        self._engine = as_engine(service)
        self._state = state
        self._taken = taken
        self._changed = changed
        self._store: Any = None
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def _creature(self) -> Any:
        return self._engine._creatures.get(self._state.creature_id)

    def open(self) -> None:
        """Its session is loaded: tell its creature how it answers there, and listen."""
        creature = self._creature
        creature.own_ways = OwnWays(
            direct='kt_send(to="its name", text="...")',
            room='kt_send(to="#name", text="...")',
            answers=lambda to: ANSWERS.format(place=self._address(to)),
            reads=lambda channel: f'`kt_look(at="{self._word()}/#{channel}")`',
        )
        store = self._engine._session_stores.get(creature.graph_id)
        if store is self._store:
            return
        self._leave()
        self._store, self._loop = store, asyncio.get_running_loop()
        if store is not None:
            store.subscribe(self._heard_event)

    def close(self) -> None:
        """The creature goes on without being a Gems."""
        self._leave()
        if (creature := self._creature) is not None:
            creature.own_ways = None

    def _leave(self) -> None:
        store, self._store = self._store, None
        if store is not None:
            store.unsubscribe(self._heard_event)

    def _word(self) -> str:
        return session_name(self._service, self._creature.graph_id)

    def _address(self, to: str) -> str:
        """``to`` alone where nothing else is called so, else with its session."""
        return f"{self._word()}/{to}" if self._taken(to) else to

    def has(self, address: str) -> bool:
        """Whether there still is a channel of this address; what became of one of
        another session is told when it is written to."""
        creature = self._creature
        name = self._named(address) if creature is not None else ""
        if name == address and "/#" in address:
            return True
        graph = self._engine._topology.graphs.get(getattr(creature, "graph_id", ""))
        return name.startswith("#") and graph is not None and name[1:] in graph.channels

    def _named(self, address: str) -> str:
        """The channel (``#name``) or creature of its session that is meant, or ""."""
        session, _, rest = address.partition("/")
        if rest and session in (self._creature.graph_id, self._word()):
            return rest
        return "" if self._taken(address) else address

    # Writing

    async def send(
        self, args: dict[str, Any], context: ToolContext | None
    ) -> Outcome | None:
        """Write to a channel or creature of its session, as the creature it is.

        ``None`` when ``args`` name neither.
        """
        to = str(args.get("to") or "").strip()
        if context is None or not to or to in USER_NAMES or self._creature is None:
            return None
        name = self._named(to)
        try:
            group = resolve_group_context(context)
        except GroupToolError:
            return None
        members = graph_members(self._engine, group.graph.graph_id)
        others = [one for one in members if one is not group.caller]
        channel = name[1:] if name.startswith("#") else ""
        target = None if channel or not name else find_called(others, name)
        if target is None and not (channel and group.graph.channels):
            return None
        text = str(args.get("text") or "").strip()
        if not text or args.get("files") or args.get("react") or args.get("act"):
            return Outcome(ONLY_WORDS.format(to=to), failed=True)
        if target is not None:
            given = {"to": target.creature_id, "message": text}
            result = await GroupSendTool()._execute(given, context)
            said = f"{target.name} has it. An answer comes to you as a message."
        else:
            if channel not in group.graph.channels:
                there = ", ".join(f"#{one}" for one in sorted(group.graph.channels))
                return Outcome(
                    f"There is no {name}. Your session has: {there}.", failed=True
                )
            if channel not in sendable_channels(group):
                return Outcome(
                    f"You only listen on {name}. Your user can let you write there.",
                    failed=True,
                )
            answers = str(args.get("reply_to") or "").strip().removeprefix("#")
            given = {"channel": channel, "message": text, "reply_to": answers}
            result = await SendChannelTool()._execute(given, context)
            said = f"It stands in {name}."
        if result.error:
            return Outcome(result.error, failed=True)
        answered(self._state, self._address(name))
        more = json.loads(result.output)
        said = " ".join(filter(None, [said, more.get("not_named")]))
        if more.get("held_for"):
            said += f" {more['note']}"
        return Outcome(said, did={"do": "wrote", "session": to, "text": text})

    # Asked in vain

    def _heard_event(self, key: str, event: dict[str, Any]) -> None:
        """A turn of a creature that answered channel messages in its own chat ended."""
        if event.get("type") == "processing_complete" and event.get("answered"):
            self._loop.call_soon_threadsafe(
                self._ended, key.rpartition(":")[0], list(event["answered"])
            )

    def _ended(self, whose: str, in_vain: list[str]) -> None:
        creature = self._creature
        if creature is None or whose != record_key(creature):
            return
        channels = creature.agent.environment.shared_channels
        for name in channels.list_channels():
            for message in getattr(channels.get(name), "history", None) or ():
                if message.message_id not in in_vain:
                    continue
                if is_asked(message, creature.creature_id):
                    said = f"{message.sender}: {plain_text(message.content)}"
                    note_room(
                        self._state,
                        self._address(f"#{name}"),
                        message.sender,
                        cut(said, ASKED_CHARS),
                    )
                    self._changed()


__all__ = ["OwnRooms"]
