"""One link while it is live: what its bot hears, and what goes to its places."""

import asyncio
import re
import zlib
from collections import deque
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable

from kohakuterrarium.modules.chat_app.base import (
    ChatApp,
    ChatEvent,
    ChatFile,
    ChatMessage,
    ChatRefused,
    Connected,
    Moved,
    Typing,
)
from kohakuterrarium.studio.chat.connections import Connection, join, leave
from kohakuterrarium.studio.chat.delivery import Delivery
from kohakuterrarium.studio.chat.inbox import Inbox
from kohakuterrarium.studio.chat.record import (
    GROUP,
    MINE,
    ChatRecord,
    Link,
    Place,
)
from kohakuterrarium.studio.chat.texts import CONNECTED, text_language
from kohakuterrarium.utils.file.entry_log import EntryLog
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

KNOWN = 1000
PASSERS_BY = 30
CATCH_UP_AGAIN_S = 60


class Wire:
    """Hears the places of one link and keeps a :class:`Delivery` for each."""

    def __init__(
        self,
        link: Link,
        kind: type[ChatApp],
        token: str,
        record: ChatRecord,
        outbox: EntryLog,
        inbox: Inbox,
        say: Callable[..., Any],
    ) -> None:
        self.link = link
        self.deliveries: dict[str, Delivery] = {}
        # Who wrote in a place and is not heard there; only while KT runs.
        self.passers_by: dict[str, dict[str, str]] = {}
        self._record = record
        self._outbox = outbox
        self._inbox = inbox
        self._say = say
        # Events, each with what is done when it is stored.
        self._events: asyncio.Queue[tuple[ChatEvent, asyncio.Future]] = asyncio.Queue()
        # Messages that were dealt with, and the texts of those that were heard; both
        # by place and id.
        self._known: deque[str] = deque(self._stored(), maxlen=KNOWN)
        self._texts: dict[str, str] = {}
        # From where a place is still to be read, as reading it failed.
        self._unread: dict[str, str] = {}
        self._connection: Connection = join(kind, token, self._take)
        self._task = asyncio.create_task(self._run(), name=f"chat_wire_{link.id}")
        for place in record.places:
            if place.link == link.id:
                self.open(place)

    @property
    def app(self) -> ChatApp:
        return self._connection.app

    @property
    def state(self) -> str:
        """connected, connecting, or problem."""
        if self._connection.connected:
            return "connected"
        return "problem" if self._connection.problem else "connecting"

    @property
    def problem(self) -> str:
        return "" if self._connection.connected else self._connection.problem

    def open(self, place: Place) -> None:
        self.deliveries[place.key] = Delivery(
            self.app, self.link, place, self._outbox, self._record
        )

    async def shut(self, place: Place) -> None:
        self.passers_by.pop(place.key, None)
        self._unread.pop(place.key, None)
        delivery = self.deliveries.pop(place.key, None)
        if delivery is not None:
            await delivery.stop()

    def look(self, places: list[str]) -> None:
        """There is something to send to these places."""
        for key in places:
            if key in self.deliveries:
                self.deliveries[key].look()

    async def stop(self) -> None:
        self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)
        await leave(self._connection, self._take)
        for delivery in self.deliveries.values():
            await delivery.stop()

    # Hearing

    def _take(self, event: ChatEvent) -> asyncio.Future:
        stored = asyncio.get_running_loop().create_future()
        self._events.put_nowait((event, stored))
        return stored

    def _stored(self) -> list[str]:
        """Messages an app may bring again after a crash."""
        places = [p for p in self._record.places if p.link == self.link.id]
        found = [f"{place.key}/{place.seen}" for place in places if place.seen]
        for heard in self._record.heard:
            found += [f"{heard.place}/{message['id']}" for message in heard.messages]
        return found

    async def _run(self) -> None:
        while True:
            event, stored = await self._events.get()
            try:
                await self._deal_with(event)
            except Exception:  # noqa: BLE001 - the next message is heard all the same
                logger.exception("A chat message could not be dealt with")
            if not stored.done():
                stored.set_result(None)

    async def _deal_with(self, event: ChatEvent) -> None:
        match event:
            case Connected():
                await self._catch_up()
            case Typing():
                self._writes(event)
            case Moved():
                if (place := self._place(event.place)) is not None:
                    place.moved_to = event.to
                    self._record.save()
                    self.deliveries[place.key].look()
            case _:
                await self._arrive(event)

    def _place(self, place_id: str) -> Place | None:
        """The linked place the app calls ``place_id``."""
        for place in self._record.places:
            if place.link == self.link.id and place_id in (place.id, place.moved_to):
                return place
        return None

    async def _catch_up(self) -> None:
        """Read what was written while there was no connection."""
        again = False
        for place in [p for p in self._record.places if p.link == self.link.id]:
            since = self._unread.setdefault(place.key, place.seen)
            if not since:
                continue
            delivery = self.deliveries[place.key]
            try:
                missed = await self.app.history(place.target, since)
            except ChatRefused as exc:
                delivery.problem = str(exc)
                continue
            except Exception as exc:  # noqa: BLE001 - tried again below
                logger.warning("The history of a chat was not read", error=str(exc))
                again = True
                continue
            for message in missed:
                await self._arrive(message)
            if missed:
                place.seen = delivery.newest = missed[-1].id
            del self._unread[place.key]
            delivery.look()
        if again:
            asyncio.get_running_loop().call_later(
                CATCH_UP_AGAIN_S, self._take, Connected()
            )

    async def _arrive(self, message: ChatMessage) -> None:
        message = self._meet(message)
        place = self._place(message.place)
        if message.edited:
            if place is not None:
                self._corrected(place, message)
            return
        known_as = f"{self.link.id}/{message.place}/{message.id}"
        if known_as in self._known:
            return
        if place is None:
            if (
                message.own
                or message.automatic
                or not message.to_bot
                or message.author_id != self.link.owner_id
            ):
                return
            place = await self._new_place(message.place)
        delivery = self.deliveries[place.key]
        self._known.append(known_as)
        delivery.newest = message.id
        if not message.own:
            # Some apps take an answer only for a while after a message.
            delivery.look()
        if message.own or message.automatic or not place.hears(message.author_id):
            place.seen = message.id
            if not (message.own or message.automatic):
                self._passed_by(place, message)
            return
        if not (message.text or message.files):
            place.seen = message.id
            self._record.save()
            hello = CONNECTED[text_language(self.link.language)]
            source = f"hello:{known_as}"
            self._say(hello, to=[place.key], source=source)
            return
        files = [await self._load(message, file) for file in message.files]
        self._remember(message)
        kept = _kept(message, message.id, message.text, files)
        self._inbox.add(place, kept, message.id)

    def _meet(self, message: ChatMessage) -> ChatMessage:
        """Who sends the code is the owner; the message without the code."""
        link = self.link
        if not link.code or link.code not in message.text or message.automatic:
            return message
        text = message.text.replace(link.code, "").strip()
        link.owner_id, link.owner_name = message.author_id, message.author
        link.code = ""
        self._record.save()
        logger.info("The owner of a chat bot is known", app=link.app)
        return replace(message, text=text, to_bot=True)

    def _writes(self, event: Typing) -> None:
        place = self._place(event.place)
        if place is not None and place.hears(event.author_id):
            self._inbox.writing(place, event.seconds)

    async def _new_place(self, place_id: str) -> Place:
        """Link the place where the owner spoke to the bot; what it is can be changed."""
        info = await self.app.describe(place_id)
        taken = {place.address for place in self._record.places}
        address, number = info.name, 1
        if address in taken and info.where:
            address = f"{info.name} ({info.where})"
        base = address
        while address in taken:
            number += 1
            address = f"{base} {number}"
        place = Place(
            link=self.link.id,
            id=place_id,
            address=address,
            where=info.where,
            kind=MINE if info.alone else GROUP,
            people={self.link.owner_id: self.link.owner_name},
            sent=self._outbox.last_seq,
        )
        self._record.places.append(place)
        self.open(place)
        logger.info("A chat place is linked", app=self.link.app, kind=place.kind)
        return place

    def _corrected(self, place: Place, message: ChatMessage) -> None:
        """A message heard before has a new text."""
        before = self._texts.get(f"{message.place}/{message.id}")
        if before is None or before == message.text:
            return
        self._remember(message)
        if self._inbox.correct(place, message.id, message.text):
            return
        kept_id = f"{message.id}~{zlib.crc32(message.text.encode()):x}"
        text = f"(corrected) {message.text}"
        self._inbox.add(place, _kept(message, kept_id, text, []), place.seen)

    def _remember(self, message: ChatMessage) -> None:
        self._texts[f"{message.place}/{message.id}"] = message.text
        while len(self._texts) > KNOWN:
            del self._texts[next(iter(self._texts))]

    def _passed_by(self, place: Place, message: ChatMessage) -> None:
        people = self.passers_by.setdefault(place.key, {})
        people.pop(message.author_id, None)
        people[message.author_id] = message.author
        while len(people) > PASSERS_BY:
            del people[next(iter(people))]

    async def _load(self, message: ChatMessage, file: ChatFile) -> dict[str, Any]:
        """Store a file at once, as its address may not hold for long."""
        try:
            content = await self.app.fetch(file)
        except Exception as exc:  # noqa: BLE001 - the text is heard without it
            logger.warning("A file of a chat was not loaded", error=str(exc))
            return {"name": file.name, "path": ""}
        safe = re.sub(r"[^\w.\- ]+", "_", file.name).strip(". ")[-80:] or "file"
        folder = self._record.path.parent / "files" / re.sub(r"\W", "", message.id)
        path = _free(folder, safe)
        await asyncio.to_thread(_write, path, content)
        return {"name": file.name, "path": str(path)}


def _kept(
    message: ChatMessage, kept_id: str, text: str, files: list[dict[str, Any]]
) -> dict[str, Any]:
    return {
        "id": kept_id,
        "author_id": message.author_id,
        "author": message.author,
        "text": text,
        "files": files,
        "at": message.at,
        "to_bot": message.to_bot,
    }


def _free(folder: Path, name: str) -> Path:
    """A path in ``folder`` that is not taken."""
    path, number = folder / name, 1
    while path.exists():
        number += 1
        path = folder / f"{number}-{name}"
    return path


def _write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


__all__ = ["Wire"]
