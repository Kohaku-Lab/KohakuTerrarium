"""A chat app in memory: people write, bots answer, connections and sends can fail."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import replace
from typing import Any

from kohakuterrarium.modules.chat_app.abilities import FILES, REACT, REPLY
from kohakuterrarium.modules.chat_app.base import (
    ChatAccount,
    ChatApp,
    ChatFile,
    ChatMessage,
    ChatRefused,
    ChatEvent,
    ChatSymbol,
    Connected,
    MessageRefused,
    Moved,
    Outgoing,
    PlaceInfo,
    Reachable,
    Reacted,
    SymbolsChanged,
    Typing,
)


class FakeChat:
    """The server side; a test writes as people and reads what the places hold."""

    def __init__(self) -> None:
        self.bots: dict[str, ChatAccount] = {}
        self.places: dict[str, PlaceInfo] = {}
        self.messages: dict[str, list[ChatMessage]] = {}
        # The Outgoing of every message a bot sent, by message id.
        self.sent: dict[str, Outgoing] = {}
        self.typed: list[str] = []
        # Every text an answer had while it was written, by its message id.
        self.grown: dict[str, list[str]] = {}
        # Pictures of emoji by the ``ref`` of their symbol.
        self.pictures: dict[str, bytes] = {}
        # The emoji of the server, and the reactions as place, message, emoji.
        self.emoji: list[ChatSymbol] = []
        self.reactions: list[tuple[str, str, str]] = []
        # Places the bot can open to be alone with somebody, by that person.
        self.private: dict[str, str] = {}
        # Taken one by one by the next sends: an error to raise; "lost" stores the
        # message and breaks before the answer.
        self.troubles: list[Any] = []
        # The link the app makes when it is asked for one, with ``{code}`` in it.
        self.pair_link = ""
        self.online: list[FakeChatApp] = []
        self._next_id = 100

    def bot(self, token: str, name: str, owner: str) -> ChatAccount:
        """Register a bot; ``owner`` is id and name, or empty where the app is silent."""
        account = ChatAccount(
            id=f"bot-{name}",
            name=name,
            owner_id=owner,
            owner_name=owner,
            pair_url="" if owner else "https://fake/start?code={code}",
        )
        self.bots[token] = account
        return account

    def place(self, place: str, *, alone: bool, where: str = "") -> None:
        self.places[place] = PlaceInfo(name=place, where=where, alone=alone)
        self.messages[place] = []

    def write(
        self,
        place: str,
        author: str,
        text: str,
        *,
        at: float,
        name: str = "",
        to_bot: bool = False,
        automatic: bool = False,
        files: dict[str, bytes] | None = None,
        symbols: tuple[ChatSymbol, ...] = (),
    ) -> ChatMessage:
        """Somebody writes; every bot that is connected hears it.

        ``author`` is their id, and what they are called when there is no ``name``.
        """
        message = ChatMessage(
            id=self._new_id(),
            place=place,
            author_id=author,
            author=name or author,
            text=text,
            at=at,
            automatic=automatic,
            to_bot=to_bot or self.places[place].alone,
            files=tuple(
                ChatFile(name, len(content), content)
                for name, content in (files or {}).items()
            ),
            symbols=symbols,
        )
        self.messages[place].append(message)
        self.tell(message)
        return message

    def has_emoji(self, *symbols: ChatSymbol) -> None:
        """The server has these emoji from now on."""
        self.emoji = list(symbols)
        for app in self.online:
            app.events.put_nowait(SymbolsChanged())

    def react(self, place: str, message: str, author: str, text: str) -> None:
        """Somebody puts an emoji on a message."""
        for app in self.online:
            app.events.put_nowait(Reacted(place, message, author, text))

    def edit(self, message: ChatMessage, text: str) -> None:
        rows = self.messages[message.place]
        new = replace(message, text=text)
        rows[rows.index(message)] = new
        self.tell(replace(new, edited=True))

    def tell(self, message: ChatMessage) -> None:
        for app in self.online:
            app.events.put_nowait(app.seen(message))

    def writes(self, place: str, author: str, seconds: float) -> None:
        """Somebody is writing in a place."""
        for app in self.online:
            app.events.put_nowait(Typing(place, author, seconds))

    def move(self, place: str, to: str) -> None:
        """The place goes on under another id."""
        self.places[to] = self.places.pop(place)
        self.messages[to] = self.messages.pop(place)
        for app in self.online:
            app.events.put_nowait(Moved(place, to))

    def opens(self, place: str) -> None:
        """The place takes messages again."""
        for app in self.online:
            app.events.put_nowait(Reachable(place))

    def cut(self) -> None:
        """Break every connection; the bots do not hear what comes until they are back."""
        for app in list(self.online):
            self.online.remove(app)
            app.events.put_nowait(ConnectionError("cut"))

    def texts(self, place: str) -> list[str]:
        """What the place shows, one line per message: ``name: text``."""
        return [f"{m.author}: {m.text}" for m in self.messages[place]]

    def _new_id(self) -> str:
        self._next_id += 1
        return str(self._next_id)

    def take(self, app: "FakeChatApp", place: str, message: Outgoing) -> str:
        trouble = self.troubles.pop(0) if self.troubles else None
        if isinstance(trouble, Exception):
            raise trouble
        if message.draft:
            return self.grow(app, place, message, message.draft)
        row = self._row(app, place, message)
        self.messages[place].append(row)
        self.sent[row.id] = message
        self.tell(row)
        if trouble == "lost":
            raise TimeoutError("no answer")
        return row.id

    def grow(
        self, app: "FakeChatApp", place: str, message: Outgoing, draft: str
    ) -> str:
        """An answer that is being written has a longer text now, or is complete."""
        rows = self.messages[place]
        if not draft:
            rows.append(self._row(app, place, message))
            draft = rows[-1].id
        at = next(n for n, row in enumerate(rows) if row.id == draft)
        if not message.text.startswith(rows[at].text):
            raise MessageRefused("What was shown cannot change.")
        rows[at] = replace(rows[at], text=message.text)
        self.sent[draft] = message
        self.grown.setdefault(draft, []).append(message.text)
        return draft

    def _row(self, app: "FakeChatApp", place: str, message: Outgoing) -> ChatMessage:
        bot = self.bots[app.token]
        return ChatMessage(
            id=self._new_id(),
            place=place,
            author_id=bot.id,
            author=message.speaker or bot.name,
            text=message.text,
            at=0,
            automatic=True,
            files=tuple(ChatFile(path.name) for path in message.files),
        )


class FakeChatApp(ChatApp):
    """The bot side; ``chat`` is the server all instances talk to."""

    chat = FakeChat()
    can = frozenset({FILES, REACT, REPLY})
    text_limit = 200
    steps = ("Make a bot.", "Copy its token.")
    steps_i18n = {"zh-TW": ("建立機器人。", "複製它的 token。")}
    errors_i18n = {"zh-TW": {"token": "{app} 不認得這個 token。再複製一次。"}}

    def __init__(self, token: str) -> None:
        super().__init__(token)
        self.events: asyncio.Queue[Any] = asyncio.Queue()

    def seen(self, message: ChatMessage) -> ChatMessage:
        """A message as this bot sees it."""
        return replace(message, own=message.author_id == self.chat.bots[self.token].id)

    async def check(self) -> ChatAccount:
        if self.token not in self.chat.bots:
            raise ChatRefused(
                "The token is wrong.",
                "Copy it again.",
                key="token",
                values={"app": "Fake"},
            )
        return self.chat.bots[self.token]

    async def receive(self) -> AsyncIterator[ChatEvent]:
        await self.check()
        self.events = asyncio.Queue()
        self.chat.online.append(self)
        yield Connected()
        while True:
            event = await self.events.get()
            if isinstance(event, Exception):
                raise event
            yield event

    async def send(self, place: str, message: Outgoing, key: str) -> str:
        return self.chat.take(self, place, message)

    async def write(self, place: str, message: Outgoing, draft: str = "") -> str:
        return self.chat.grow(self, place, message, draft)

    async def history(self, place: str, after: str) -> list[ChatMessage]:
        return [
            self.seen(message)
            for message in self.chat.messages[place]
            if not after or int(message.id) > int(after)
        ]

    async def describe(self, place: str) -> PlaceInfo:
        return self.chat.places[place]

    async def fetch(self, file: ChatFile) -> bytes:
        return file.ref

    async def portrait(self) -> bytes:
        return self.chat.pictures.get("portrait", b"")

    async def picture(self, symbol: ChatSymbol) -> bytes:
        return self.chat.pictures[symbol.ref]

    async def symbols(
        self, place: str, seen: tuple[ChatSymbol, ...]
    ) -> list[ChatSymbol]:
        return self.chat.emoji

    async def react(self, place: str, message: str, emoji: str) -> None:
        if message not in {row.id for row in self.chat.messages[place]}:
            raise MessageRefused("The message is gone.")
        self.chat.reactions.append((place, message, emoji))

    async def pair_link(self, code: str) -> str:
        return self.chat.pair_link.format(code=code)

    async def private_place(self, owner_id: str) -> str:
        return self.chat.private.get(owner_id, "")

    async def typing(self, place: str) -> None:
        self.chat.typed.append(place)

    async def close(self) -> None:
        if self in self.chat.online:
            self.chat.online.remove(self)


__all__ = ["FakeChat", "FakeChatApp"]
