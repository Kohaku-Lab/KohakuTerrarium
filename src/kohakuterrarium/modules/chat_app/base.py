"""What a chat app (Discord, Telegram, ...) gives KT so that people can talk through it.

A package names its class under ``chat_apps:`` in ``kohaku.yaml``. KT decides who is
heard, what is sent where and what to do after a crash; the class only speaks the
protocol of the app.
"""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError, KTError
from kohakuterrarium.modules.chat_app.abilities import FILES, REACT, ChatAction


@dataclass(frozen=True)
class ChatProblem:
    """What does not work, for the user: in English, and how to find it in their language.

    ``key`` names the sentences in :attr:`ChatApp.errors_i18n`, where ``{name}`` stands
    for a value; the page shows ``text`` in a language that lacks the key.
    """

    text: str
    key: str = ""
    values: dict[str, str] = field(default_factory=dict)


class ChatRefused(InvalidRequestError):
    """The app refuses until the user does something; ``fix`` says what to click.

    ``key`` and ``values`` are those of a :class:`ChatProblem`.
    """

    def __init__(
        self,
        message: str,
        fix: str = "",
        *,
        key: str = "",
        values: dict[str, str] | None = None,
    ) -> None:
        super().__init__(f"{message} {fix}".strip())
        self.message = message
        self.fix = fix
        self.key = key
        self.values = dict(values or {})

    @property
    def problem(self) -> ChatProblem:
        return ChatProblem(str(self), self.key, self.values)

    def payload(self) -> dict[str, Any]:
        return {"detail": str(self), "problem": asdict(self.problem)}


class MessageRefused(ChatRefused):
    """This one message is never accepted; the ones after it may be."""


class NotNow(KTError):
    """Nothing may be sent to this place at present; KT keeps it and sends it later.

    ``again_in`` is in seconds; without it, after the next message from the place or
    :class:`Reachable`. ``message`` says why, and what the user can do about it;
    ``key`` and ``values`` are those of a :class:`ChatProblem`.
    """

    def __init__(
        self,
        message: str = "",
        again_in: float | None = None,
        *,
        key: str = "",
        values: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message or "The app takes nothing there at present.")
        self.again_in = again_in
        self.problem = ChatProblem(
            str(self), key if message else "not_now", dict(values or {})
        )


@dataclass(frozen=True)
class ChatAccount:
    """Who the token belongs to; ``owner_id`` is the first one who is heard.

    An app that does not tell the owner leaves ``owner_id`` empty: then the first one
    who sends the bot KT's code is. ``pair_url`` is a link that does so, with
    ``{code}`` in it.
    """

    id: str
    name: str
    owner_id: str = ""
    owner_name: str = ""
    # Where the user adds the bot to a place; empty when that is not needed.
    invite_url: str = ""
    pair_url: str = ""
    # What does not work yet: whole sentences that say what to click, or the refusal.
    problems: tuple[str | ChatRefused, ...] = ()


@dataclass(frozen=True)
class ChatFile:
    """A file in a message; ``ref`` is whatever :meth:`ChatApp.fetch` needs."""

    name: str
    size: int = 0
    ref: Any = None


@dataclass(frozen=True)
class ChatSymbol:
    """A small picture that stands in a text by its name: an emoji of a server, a
    sticker, a GIF chosen from a list.

    ``token`` is how it reads in the text, such as ``:wave:`` or ``[sticker: Wave]``.
    """

    token: str
    # The same picture has the same key in one app.
    key: str
    # What :meth:`ChatApp.picture` needs, as JSON; None when there is no picture.
    ref: Any = None
    # What it shows, for who cannot see it.
    about: str = ""


@dataclass(frozen=True)
class ChatMessage:
    """One message somebody wrote in a place."""

    # Unique in its place.
    id: str
    place: str
    author_id: str
    author: str
    text: str
    # Seconds since 1970.
    at: float
    files: tuple[ChatFile, ...] = ()
    # Those whose tokens are in ``text``.
    symbols: tuple[ChatSymbol, ...] = ()
    # Written by this bot, also when it spoke under the name of the user.
    own: bool = False
    # Written by another program.
    automatic: bool = False
    # Written to this bot alone: a private chat, or the bot is mentioned.
    to_bot: bool = False
    # A new text for a message that was written before.
    edited: bool = False


@dataclass(frozen=True)
class Connected:
    """The connection is new: messages may have been missed before it."""


@dataclass(frozen=True)
class Moved:
    """A place has got another id."""

    place: str
    to: str


@dataclass(frozen=True)
class Reachable:
    """A place takes messages again without anybody having written there."""

    place: str


@dataclass(frozen=True)
class Reacted:
    """Somebody has put an emoji on a message, or taken it away.

    ``text`` is the emoji, or the token of ``symbol``.
    """

    place: str
    message: str
    author_id: str
    text: str
    symbol: ChatSymbol | None = None
    taken_away: bool = False


@dataclass(frozen=True)
class SymbolsChanged:
    """What :meth:`ChatApp.symbols` answers may be different now."""


@dataclass(frozen=True)
class Typing:
    """Somebody is writing in a place; what is collected there waits for it."""

    place: str
    author_id: str
    # How long this holds unless a message or the next sign comes.
    seconds: float = 10


@dataclass(frozen=True)
class PlaceInfo:
    """A private chat or a channel; ``alone`` when only the owner reads it."""

    name: str
    where: str = ""
    alone: bool = False


@dataclass(frozen=True)
class Outgoing:
    """One message to send; ``speaker`` is the user's name when the words are the user's."""

    text: str
    speaker: str = ""
    files: tuple[Path, ...] = ()
    # Should not ring: more is to come.
    quiet: bool = False
    # The id of the message it answers; empty for none.
    reply_to: str = ""
    # The newest message of those who are heard there, and when it came: for an app
    # that takes answers only for a while.
    last: str = ""
    last_at: float = 0
    # Said on the way to an answer that is still to come.
    interim: bool = False
    # Words to put below the text when the app takes no other message there for now;
    # empty when nothing else waits.
    if_last: str = ""
    # What :meth:`ChatApp.write` returned for the beginning of this text.
    draft: str = ""


# What a connection tells.
ChatEvent = (
    ChatMessage | Connected | Moved | Reachable | Reacted | SymbolsChanged | Typing
)


class ChatApp(ABC):
    """One bot of one chat app, made from its token."""

    # The longest text of one message.
    text_limit: int = 2000
    # The largest file that can be sent, in bytes.
    file_limit: int = 10 * 1024 * 1024
    # How many files go with one message, and how many bytes they are together.
    files_limit: int = 10
    upload_limit: int = 25 * 1024 * 1024
    # The longest text in one message with files; None is ``text_limit``.
    caption_limit: int | None = None
    # Whether ``receive`` is asked for the next event only when KT has stored the last
    # one. For apps that keep a message until the bot confirms it.
    confirms: bool = False
    # What is possible there beside text: ``REACT``, ``REPLY``, ``FILES``, ``STREAM``. A
    # class that does not say it has files, and reactions when it writes :meth:`react`.
    can: frozenset[str] = frozenset({FILES})
    # What only this app knows; :meth:`act` does it.
    actions: tuple[ChatAction, ...] = ()
    # Whether a text may appear there that the user wrote in KT.
    shows_user: bool = True
    # The names of the parts of a token, as the app shows them; KT asks for each and
    # joins them with ``:``. Empty for a token of one part.
    token_parts: tuple[str, ...] = ()
    # Whether a person has another id in every place. The owner then links a further
    # place by writing a code of KT to the bot there.
    ids_differ: bool = False
    # What the user does to get a token, one sentence each; links in Markdown.
    steps: tuple[str, ...] = ()
    # The same in other languages of the page, by locale such as ``zh-TW``.
    steps_i18n: dict[str, tuple[str, ...]] = {}
    # What a :class:`ChatRefused` says, by locale and then by its key.
    errors_i18n: dict[str, dict[str, str]] = {}

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if "react" in cls.__dict__ and "can" not in cls.__dict__:
            cls.can |= {REACT}

    def __init__(self, token: str) -> None:
        self.token = token

    @abstractmethod
    async def check(self) -> ChatAccount:
        """Whose token it is, and what is missing; raises :class:`ChatRefused`."""

    @abstractmethod
    def receive(self) -> AsyncIterator[ChatEvent]:
        """Connect and yield what is written; connects again by itself."""

    @abstractmethod
    async def send(self, place: str, message: Outgoing, key: str) -> str:
        """Send one message and return its id.

        ``key`` is the same when the same message is sent again. Any error that is
        not :class:`ChatRefused` or :class:`NotNow` means it may have arrived;
        :class:`MessageRefused` passes over this message alone.
        """

    async def write(self, place: str, message: Outgoing, draft: str = "") -> str:
        """Show the beginning of an answer that is still being written.

        ``draft`` is what the last call for this answer returned. Every text begins with
        the one before, and :meth:`send` with ``message.draft`` completes the answer.
        Empty when the place cannot show it: the whole answer is sent then.
        """
        return ""

    async def history(self, place: str, after: str) -> list[ChatMessage]:
        """Messages after the id ``after``, oldest first; empty: the newest ones.

        Without it KT cannot look whether a message has arrived, and sends it again
        when that is unclear.
        """
        return []

    async def describe(self, place: str) -> PlaceInfo:
        """The name of a place and who reads it."""
        return PlaceInfo(name=place)

    async def fetch(self, file: ChatFile) -> bytes:
        """The content of a file of a message."""
        raise ChatRefused("Files cannot be loaded from this app.")

    async def picture(self, symbol: ChatSymbol) -> bytes:
        """The picture of a symbol, from the servers of the app alone."""
        return await self.fetch(ChatFile(symbol.token, ref=symbol.ref))

    async def portrait(self) -> bytes:
        """The picture people see beside the bot's name; empty without one."""
        return b""

    async def explain(self, symbol: ChatSymbol) -> str:
        """What a symbol shows, in words; asked for when its picture is not seen."""
        return symbol.about

    async def symbols(
        self, place: str, seen: tuple[ChatSymbol, ...]
    ) -> list[ChatSymbol] | None:
        """Those the bot may write in a place; ``seen`` are the ones people used.

        None as long as the app cannot tell; :class:`SymbolsChanged` follows then.
        :meth:`send` gets their tokens in the text and puts in what the app wants.
        """
        return []

    async def react(self, place: str, message: str, emoji: str) -> None:
        """Put an emoji, or the token of a symbol, on a message."""
        raise MessageRefused("This app has no reactions.")

    async def act(self, place: str, name: str, arguments: dict[str, Any]) -> str:
        """Do one of :attr:`actions` in a place; what came of it, in a sentence.

        ``arguments`` holds every one that may not be left out, and none that the
        action does not name.
        """
        raise MessageRefused("This app has no actions.")

    async def pair_link(self, code: str) -> str:
        """A link that sends ``code`` to the bot when the owner opens it.

        For an app that has to be asked for it; else :attr:`ChatAccount.pair_url`.
        """
        return ""

    async def private_place(self, owner_id: str) -> str:
        """The place where the owner and the bot are alone, opened if need be.

        Empty in an app where only a person can begin.
        """
        return ""

    async def typing(self, place: str) -> None:
        """Show for some seconds that an answer is being written."""

    async def close(self) -> None:
        """Give back what the instance holds; it is not used again."""


__all__ = [
    "ChatAccount",
    "ChatApp",
    "ChatEvent",
    "ChatFile",
    "ChatMessage",
    "ChatProblem",
    "ChatRefused",
    "ChatSymbol",
    "Connected",
    "MessageRefused",
    "Moved",
    "NotNow",
    "Outgoing",
    "PlaceInfo",
    "Reachable",
    "Reacted",
    "SymbolsChanged",
    "Typing",
]
