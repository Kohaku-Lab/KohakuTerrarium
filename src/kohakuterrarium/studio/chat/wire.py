"""One link while it is live: what its bot hears, and what goes to its places."""

import asyncio
import re
import secrets
import time
import zlib
from collections import deque
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable

from kohakuterrarium.modules.chat_app.base import (
    ChatApp,
    ChatEvent,
    ChatFile,
    ChatMessage,
    ChatProblem,
    ChatRefused,
    Connected,
    Moved,
    Reachable,
    Reacted,
    SymbolsChanged,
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
from kohakuterrarium.studio.chat.symbols.shelf import SymbolShelf
from kohakuterrarium.studio.chat.texts import CONNECTED, HELLO, text_language
from kohakuterrarium.utils.file.entry_log import EntryLog
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

KNOWN = 1000
PASSERS_BY = 30
CATCH_UP_AGAIN_S = 60
# What stood in a private chat before it was linked is answered up to this age.
WAITING_S = 86400


@dataclass(frozen=True)
class _Meeting:
    """The private chat with the owner stands open."""

    place: str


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
        shelf: SymbolShelf,
    ) -> None:
        self.link = link
        self.deliveries: dict[str, Delivery] = {}
        # Who wrote in a place and is not heard there, by id: the name, and whether it
        # was to the bot; only while KT runs.
        self.passers_by: dict[str, dict[str, tuple[str, bool]]] = {}
        self._record = record
        self._outbox = outbox
        self._inbox = inbox
        self._say = say
        self._shelf = shelf
        # Events, each with what is done when it is stored.
        self._events: asyncio.Queue[tuple[ChatEvent | _Meeting, asyncio.Future]] = (
            asyncio.Queue()
        )
        # Messages that were dealt with, and the texts of those that were heard; both
        # by place and id.
        stored = self._stored()
        self._known: deque[str] = deque(stored, maxlen=KNOWN + len(stored))
        self._texts: dict[str, str] = {}
        # From where a place is still to be read, as reading it failed.
        self._unread: dict[str, str] = {}
        self._looking: asyncio.Task | None = None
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
    def problem(self) -> ChatProblem | None:
        return None if self._connection.connected else self._connection.problem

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
        tasks = [task for task in (self._task, self._looking) if task]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for delivery in self.deliveries.values():
            await delivery.stop()
        await leave(self._connection, self._take)
        self._shelf.forget(self.app)

    async def _look(self) -> None:
        """Learn once per process what the bot looks like."""
        try:
            found = await self._shelf.portrait(self.link.id, self.app)
        except Exception as exc:  # noqa: BLE001 - the one before stays
            logger.warning("The picture of a bot was not loaded", error=str(exc))
            return
        if found != self.link.portrait:
            self.link.portrait = found
            self._record.save()

    # The first words

    async def meet_owner(self) -> None:
        """Open the private chat with the owner, where the app lets a bot begin."""
        if not self.link.owner_id:
            return
        try:
            place = await self.app.private_place(self.link.owner_id)
        except Exception as exc:  # noqa: BLE001 - the owner can write first
            logger.warning("The private chat was not opened", error=str(exc))
            return
        if place:
            self._take(_Meeting(place))

    async def _begin(self, place_id: str) -> None:
        """Greet the owner once, and hear what they wrote before the bot was linked."""
        if self._place(place_id) is not None:
            return
        place = await self._new_place(
            place_id, self.link.owner_id, self.link.owner_name
        )
        try:
            before = await self.app.history(place_id, "")
        except Exception as exc:  # noqa: BLE001 - the greeting goes out all the same
            logger.warning("The history of a chat was not read", error=str(exc))
            before = []
        words = HELLO[text_language(self.link.language)].format(name=self.link.name)
        self._say(words, to=[place.key], source=f"begin:{place.key}")
        own = [i for i, message in enumerate(before) if message.own]
        for message in before[own[-1] + 1 if own else 0 :]:
            if message.at > time.time() - WAITING_S:
                await self._arrive(message)
        if before:
            place.saw(before[-1].id)
        self._record.save()

    # Hearing

    def _take(self, event: ChatEvent | _Meeting) -> asyncio.Future:
        stored = asyncio.get_running_loop().create_future()
        self._events.put_nowait((event, stored))
        return stored

    def _stored(self) -> list[str]:
        """Messages an app may bring again after a crash."""
        places = [p for p in self._record.places if p.link == self.link.id]
        return [f"{p.link}/{p.target}/{seen}" for p in places for seen in p.recent]

    async def _run(self) -> None:
        while True:
            event, stored = await self._events.get()
            try:
                await self._deal_with(event)
            except Exception:  # noqa: BLE001 - the next message is heard all the same
                logger.exception("A chat message could not be dealt with")
            if not stored.done():
                stored.set_result(None)

    async def _deal_with(self, event: ChatEvent | _Meeting) -> None:
        match event:
            case Connected():
                self._looking = self._looking or asyncio.create_task(self._look())
                await self._catch_up()
                await self._learn_symbols()
            case _Meeting():
                await self._begin(event.place)
            case SymbolsChanged():
                await self._learn_symbols()
            case Reacted():
                await self._reacted(event)
            case Typing():
                self._writes(event)
            case Reachable():
                if (place := self._place(event.place)) is not None:
                    self.deliveries[place.key].look()
            case Moved():
                if (place := self._place(event.place)) is not None:
                    place.moved_to, place.recent = event.to, []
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
                delivery.problem = exc.problem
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
        place = self._place(message.place)
        message, may_link = self._meet(message, place)
        if message.edited:
            if place is not None:
                await self._corrected(place, message)
            return
        known_as = f"{self.link.id}/{message.place}/{message.id}"
        if known_as in self._known:
            return
        if place is None:
            if message.own or message.automatic or not message.to_bot or not may_link:
                return
            is_owner = message.author_id == self.link.owner_id
            name = self.link.owner_name if is_owner else message.author
            place = await self._new_place(message.place, message.author_id, name)
        delivery = self.deliveries[place.key]
        self._known.append(known_as)
        delivery.newest = message.id
        if not message.own:
            # Some apps take an answer only for a while after a message.
            delivery.look()
        if message.own or message.automatic or not place.hears(message.author_id):
            place.saw(message.id)
            if not (message.own or message.automatic):
                self._passed_by(place, message)
            return
        words = message.text or " ".join(file.name for file in message.files)
        place.has_heard(message.id, words, at=time.time())
        if not (message.text or message.files):
            place.saw(message.id)
            self._record.save()
            hello = CONNECTED[text_language(self.link.language)]
            source = f"hello:{known_as}"
            self._say(hello, to=[place.key], source=source)
            return
        files = [await self._load(message, file) for file in message.files]
        self._remember(message)
        kept = _kept(message, message.id, message.text, files)
        kept["symbols"] = await self._symbols(message)
        kept["reactions"], place.reactions = place.reactions, []
        self._inbox.add(place, kept, message.id)

    async def _symbols(self, message: ChatMessage) -> list[dict[str, Any]]:
        """Each picture in a message once."""
        found = {symbol.key: symbol for symbol in message.symbols}
        taken = (
            self._shelf.take(self.link.app, self.app, symbol)
            for symbol in found.values()
        )
        return list(await asyncio.gather(*taken))

    def _meet(
        self, message: ChatMessage, place: Place | None
    ) -> tuple[ChatMessage, bool]:
        """The message without a code of KT, and whether its author may link a place.

        Who sends the first code is the owner; the code for places is good for one.
        """
        link = self.link
        if message.automatic or message.own:
            return message, False
        if link.code and link.code in message.text:
            code, link.code = link.code, ""
            link.owner_id, link.owner_name = message.author_id, message.author
            logger.info("The owner of a chat bot is known", app=link.app)
        elif link.place_code and link.place_code in message.text and message.to_bot:
            code = link.place_code
            if place is not None:
                place.people[message.author_id] = message.author
        else:
            return message, message.author_id == link.owner_id
        link.place_code = new_place_code() if self.app.ids_differ else ""
        self._record.save()
        text = message.text.replace(code, "").strip()
        return replace(message, text=text, to_bot=True), True

    def _writes(self, event: Typing) -> None:
        place = self._place(event.place)
        if place is not None and place.hears(event.author_id):
            self._inbox.writing(place, event.seconds)

    async def _reacted(self, event: Reacted) -> None:
        """Keep an emoji on a message of the bot; it is no reason to wake anybody."""
        place = self._place(event.place)
        if place is None or not place.hears(event.author_id):
            return
        if event.message not in place.said:
            return
        author = place.people.get(event.author_id) or self.link.owner_name
        reaction = {
            "author": author,
            "emoji": event.text,
            "message": event.message,
            "to": place.said[event.message],
        }
        if event.symbol is not None and not event.taken_away:
            await self._shelf.take(self.link.app, self.app, event.symbol)
        place.reacted(reaction, taken_away=event.taken_away)
        self._record.save()

    async def _learn_symbols(self) -> None:
        """Ask the app which emoji the bot can write in each place."""
        changed = False
        seen = self._shelf.seen(self.link.app)
        for place in [p for p in self._record.places if p.link == self.link.id]:
            try:
                found = await self.app.symbols(place.target, seen)
            except Exception as exc:  # noqa: BLE001 - the names of before still hold
                logger.warning("The emoji of a chat were not read", error=str(exc))
                continue
            if found is not None:
                offered = self._shelf.offer(self.link.app, self.app, place, found)
                changed = offered or changed
        if changed:
            self._record.save()

    async def _new_place(self, place_id: str, owner_id: str, name: str) -> Place:
        """Link the place where the owner, there ``owner_id``, spoke to the bot; what it
        is can be changed."""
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
            people={owner_id: name},
            owner_id=owner_id if self.app.ids_differ else "",
            sent=self._outbox.last_seq,
        )
        self._record.places.append(place)
        self.open(place)
        await self._learn_symbols()
        logger.info("A chat place is linked", app=self.link.app, kind=place.kind)
        return place

    async def _corrected(self, place: Place, message: ChatMessage) -> None:
        """A message heard before has a new text, or its pictures are known now."""
        before = self._texts.get(f"{message.place}/{message.id}")
        if before is None or (before == message.text and not message.symbols):
            return
        self._remember(message)
        symbols = await self._symbols(message)
        if self._inbox.correct(place, message.id, message.text, symbols):
            return
        if before == message.text:
            return
        kept_id = f"{message.id}~{zlib.crc32(message.text.encode()):x}"
        text = f"(corrected) {message.text}"
        kept = _kept(message, kept_id, text, []) | {"symbols": symbols}
        self._inbox.add(place, kept, place.seen)

    def _remember(self, message: ChatMessage) -> None:
        self._texts[f"{message.place}/{message.id}"] = message.text
        while len(self._texts) > KNOWN:
            del self._texts[next(iter(self._texts))]

    def _passed_by(self, place: Place, message: ChatMessage) -> None:
        people = self.passers_by.setdefault(place.key, {})
        _name, spoke = people.pop(message.author_id, ("", False))
        people[message.author_id] = message.author, spoke or message.to_bot
        while len(people) > PASSERS_BY:
            others = (one for one, (_, spoke) in people.items() if not spoke)
            del people[next(others, next(iter(people)))]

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


def new_place_code() -> str:
    return secrets.token_hex(4)


def _kept(
    message: ChatMessage, kept_id: str, text: str, files: list[dict[str, Any]]
) -> dict[str, Any]:
    return {
        "id": kept_id,
        "author_id": message.author_id,
        "author": message.author,
        "text": text,
        "files": files,
        "symbols": [],
        "reactions": [],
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


__all__ = ["Wire", "new_place_code"]
