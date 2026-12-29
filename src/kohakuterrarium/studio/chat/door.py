"""The door of one creature to its chat apps: set up, heard through, spoken through."""

import asyncio
import secrets
import shutil
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError, KTError, NotFoundError
from kohakuterrarium.llm.profiles.api_keys import save_api_key, stored_key
from kohakuterrarium.modules.chat_app.abilities import STREAM
from kohakuterrarium.modules.chat_app.base import (
    ChatAccount,
    ChatApp,
    ChatProblem,
    ChatRefused,
)
from kohakuterrarium.stickers import has_mark, shelf, take_out
from kohakuterrarium.studio.chat.apps import chat_app_class, title_of
from kohakuterrarium.studio.chat.inbox import Clock, Inbox, Resident
from kohakuterrarium.studio.chat.record import (
    KINDS,
    ChatRecord,
    Link,
    Place,
)
from kohakuterrarium.studio.chat.symbols.shelf import SymbolShelf
from kohakuterrarium.studio.chat.wire import Wire, new_place_code
from kohakuterrarium.utils.file.entry_log import EntryLog
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

OUTBOX_KEPT = 2000
SOURCES_KEPT = 1000
# The longest time a place may collect.
LONGEST_WAIT_S = 3600
LONGEST_ACT_S = 60
# How long it is watched whether something said in a place arrives.
ARRIVES_S = 10


@dataclass(frozen=True)
class Held:
    """What cannot be sent to a place at present; it goes out by itself later."""

    problem: ChatProblem
    count: int
    since: float


class ChatDoor:
    """Links, places and messages of one creature, kept in ``folder``."""

    def __init__(self, folder: Path, resident: Resident, clock: Clock) -> None:
        self._folder = folder
        self._resident = resident
        self.record = ChatRecord.load(folder / "door.json")
        self._outbox = EntryLog(folder / "outbox.jsonl", keep=OUTBOX_KEPT)
        self._sources = {
            entry["source"] for entry in self._outbox.page(SOURCES_KEPT)
        } - {""}
        self.symbols = SymbolShelf(folder / "symbols")
        self.inbox = Inbox(self.record, resident, clock, self._typing, self.say)
        self._wires: dict[str, Wire] = {}
        self._broken: dict[str, ChatProblem] = {}
        self._lock = asyncio.Lock()

    @property
    def is_used(self) -> bool:
        return bool(self.record.links)

    async def start(self) -> None:
        self.inbox.start()
        async with self._lock:
            for link in self.record.links:
                if link.id not in self._wires:
                    await self._open(link)

    async def stop(self) -> None:
        async with self._lock:
            wires, self._wires = list(self._wires.values()), {}
            for wire in wires:
                await wire.stop()
        await self.inbox.stop()
        if self.is_used:
            self.record.save()

    async def delete(self) -> None:
        """Forget everything, the tokens too; the door has been stopped."""
        for link in self.record.links:
            await asyncio.to_thread(save_api_key, link.token_name, "")
        self.record.links, self.record.places = [], []
        await asyncio.to_thread(shutil.rmtree, self._folder, ignore_errors=True)

    # Setting up

    async def add_link(self, app: str, token: str, language: str = "") -> Link:
        """Link the bot of ``token``; one that is linked already gets the new token.

        ``language`` is the one the user sets it up in.
        """
        token = token.strip()
        if not token:
            raise InvalidRequestError("Paste the token of the bot")
        kind = await asyncio.to_thread(chat_app_class, app)
        async with _asked(kind, token) as bot:
            account = await bot.check()
            link = next(
                (
                    known
                    for known in self.record.links
                    if (known.app, known.account_id) == (app, account.id)
                ),
                None,
            ) or Link(id=secrets.token_hex(4), app=app)
            await _describe(link, bot, account)
        async with self._lock:
            if link not in self.record.links:
                self.record.links.append(link)
            link.language = language or link.language
            await asyncio.to_thread(save_api_key, link.token_name, token)
            self.record.save()
            await self._open(link)
            if wire := self._wires.get(link.id):
                await wire.meet_owner()
        return link

    async def check_link(self, link_id: str) -> Link:
        """Ask the app again whose bot it is and what is missing, and connect anew."""
        link = self._link(link_id)
        kind = await asyncio.to_thread(chat_app_class, link.app)
        token = await asyncio.to_thread(stored_key, link.token_name)
        async with _asked(kind, token) as bot:
            await _describe(link, bot, await bot.check())
        async with self._lock:
            self.record.save()
            await self._open(link)
        return link

    async def remove_link(self, link_id: str) -> None:
        """Forget a bot with its places and its token."""
        link = self._link(link_id)
        async with self._lock:
            wire = self._wires.pop(link_id, None)
            if wire is not None:
                await wire.stop()
            for place in [p for p in self.record.places if p.link == link_id]:
                self.inbox.forget(place.key)
                self.record.places.remove(place)
            self.record.links.remove(link)
            self._broken.pop(link_id, None)
            self.record.save()
            await asyncio.to_thread(save_api_key, link.token_name, "")

    def change_place(self, key: str, values: dict[str, Any]) -> Place:
        """Change ``kind``, ``everybody``, ``people`` (id: name), ``collect_seconds``
        or ``shows_typing``, all or nothing."""
        place = self._place(key)
        collect = values.get("collect_seconds", place.collect_seconds)
        typing = values.get("shows_typing", place.shows_typing)
        kind = values.get("kind", place.kind)
        everybody = values.get("everybody", place.everybody)
        people = values.get("people", place.people)
        if kind not in KINDS:
            raise InvalidRequestError(f"A place is one of {', '.join(KINDS)}")
        if not isinstance(everybody, bool) or not isinstance(typing, bool):
            raise InvalidRequestError(
                "'everybody' and 'shows_typing' are true or false"
            )
        if collect is not None and not (
            isinstance(collect, (int, float)) and 0 <= collect <= LONGEST_WAIT_S
        ):
            raise InvalidRequestError(
                f"'collect_seconds' is a number from 0 to {LONGEST_WAIT_S}"
            )
        if not isinstance(people, dict) or not all(
            isinstance(word, str) for pair in people.items() for word in pair
        ):
            raise InvalidRequestError("'people' holds a name for every id")
        place.kind, place.everybody, place.people = kind, everybody, dict(people)
        place.collect_seconds, place.shows_typing = collect, typing
        self.record.save()
        return place

    async def remove_place(self, key: str) -> None:
        """Forget a place; the owner can link it again by writing to the bot there."""
        place = self._place(key)
        wire = self._wires.get(place.link)
        if wire is not None:
            await wire.shut(place)
        self.inbox.forget(key)
        self.record.places.remove(place)
        self.record.save()

    def find(self, address: str) -> Place | None:
        """The place that is called ``address``."""
        wanted = address.strip().casefold()
        return next(
            (p for p in self.record.places if p.address.casefold() == wanted), None
        )

    def show(self) -> list[dict[str, Any]]:
        """Every link with its state and places, for the setup; never a token."""
        rows = []
        for link in self.record.links:
            wire = self._wires.get(link.id)
            problem = wire.problem if wire else self._broken.get(link.id)
            rows.append(
                {
                    "id": link.id,
                    "app": link.app,
                    "name": link.name,
                    "owner": link.owner_name,
                    "invite_url": link.invite_url,
                    "pair": _pair(link),
                    "place_code": "" if link.code else link.place_code,
                    "state": wire.state if wire else "problem",
                    "problems": [
                        *([asdict(problem)] if problem else []),
                        *link.problems,
                    ],
                    "places": [
                        self._show_place(place, wire)
                        for place in self.record.places
                        if place.link == link.id
                    ],
                }
            )
        return rows

    # Speaking

    def say(
        self,
        text: str,
        *,
        source: str,
        user: bool = False,
        to: list[str] | None = None,
        not_to: str = "",
        files: list[str] | None = None,
        quiet: bool = False,
        reply_to: str = "",
    ) -> bool:
        """Send ``text`` to the places ``to``, else to every place of the user.

        ``source`` names where it comes from; what was sent once is not sent again.
        ``reply_to`` is the message it answers, in the one place of ``to``.
        Returns whether it goes anywhere; a mark that names no sticker is nothing.
        """
        places = to if to is not None else [p.key for p in self.record.mine()]
        places = [key for key in places if key != not_to]
        if not places or source in self._sources:
            return bool(places)
        text, stickers = self._without_stickers(text, places, user=user)
        if not (text or files or stickers):
            return False
        self._sources.add(source)
        self.symbols.used_in(text)
        self._put_out(
            source=source,
            text=text,
            user=user,
            places=places,
            files=files or [],
            stickers=stickers,
            quiet=quiet,
            reply_to=reply_to,
        )
        return True

    def readers(self) -> list[Place]:
        """The user's own places that can show an answer while it is written."""
        return [
            place
            for place in self.record.mine()
            if place.shows_typing
            and place.link in self._wires
            and STREAM in self.app_of(place).can
        ]

    def writes(self, text: str) -> None:
        """An answer to the user is written so far; ``say`` completes it."""
        for place in self.readers():
            delivery = self._wires[place.link].deliveries.get(place.key)
            if delivery is not None:
                shown = self._without_stickers(text, [place.key], user=False)[0]
                delivery.writes(shown)

    def wrote(self) -> None:
        """No answer is being written any more."""
        for wire in self._wires.values():
            for delivery in wire.deliveries.values():
                delivery.leave_off()

    def _without_stickers(
        self, text: str, places: list[str], *, user: bool
    ) -> tuple[str, list[str]]:
        """The text without its stickers of KT, and those; one an app knows stays."""
        if not has_mark(text):
            return text, []
        there = [p for key in places if (p := self.record.place(key)) is not None]
        text, stickers = take_out(
            text,
            shelf(),
            chosen=not user,
            look=self._resident.figure,
            keeps=lambda mark: any(self.symbols.can_write(p, mark) for p in there),
        )
        return text, [sticker.key for sticker in stickers]

    def react(self, place: Place, emoji: str, message: str = "") -> None:
        """Put an emoji on ``message``, else on the last one read from ``place``."""
        self.symbols.used_in(emoji)
        self._put_out(
            source="",
            text="",
            user=False,
            places=[place.key],
            react={"message": message or place.read or place.heard, "emoji": emoji},
        )

    async def act(self, place: Place, name: str, arguments: dict[str, Any]) -> str:
        """Let the app do an action of its own; what came of it."""
        wire = self._wires.get(place.link)
        if wire is None:
            raise ChatRefused(f"{place.address} is not connected.")
        doing = wire.app.act(place.target, name, arguments)
        return await asyncio.wait_for(doing, LONGEST_ACT_S)

    def app_of(self, place: Place) -> ChatApp | type[ChatApp]:
        """What declares the limits and abilities of a place."""
        wire = self._wires.get(place.link)
        return wire.app if wire is not None else ChatApp

    def last_of_mine(self) -> Place | None:
        """The user's own place where they wrote last."""
        return max(self.record.mine(), key=lambda place: place.heard_at, default=None)

    def _put_out(self, **entry: Any) -> None:
        self._outbox.append({"at": time.time(), **entry})
        for wire in self._wires.values():
            wire.look(entry["places"])

    @property
    def last_out(self) -> int:
        """The number of the last thing given to a place; it rises with each."""
        return self._outbox.last_seq

    def has_sent(self, source: str) -> bool:
        """Whether something from ``source`` was given to the places lately."""
        return source in self._sources

    async def outcome(self, place: Place) -> str:
        """What becomes of the last thing said in ``place``; empty when it arrives.

        It is watched for a moment only; what takes longer is on its way.
        """
        wire = self._wires.get(place.link)
        delivery = wire.deliveries.get(place.key) if wire else None
        if delivery is not None and not wire.problem:
            seq = self._outbox.last_seq
            try:
                await asyncio.wait_for(delivery.tried(seq), ARRIVES_S)
            except asyncio.TimeoutError:
                pass
            if delivery.refused[0] == seq:
                return f"{place.address} did not take it: {delivery.refused[1]}"
            if place.sent >= seq:
                return ""
        problem = self._held_by(place)
        if problem is None:
            return f"It is on its way: {place.address} has not taken it yet."
        return f"It waits in KT and is sent as soon as that is possible. {problem.text}"

    def held(self, place: Place) -> Held | None:
        """What waits in KT as it cannot be sent to ``place``."""
        wire, problem = self._wires.get(place.link), self._held_by(place)
        delivery = wire.deliveries.get(place.key) if wire else None
        if delivery is None or problem is None or not place.held_since:
            return None
        return Held(problem, len(delivery.waiting()), place.held_since)

    def _held_by(self, place: Place) -> ChatProblem | None:
        wire = self._wires.get(place.link)
        delivery = wire.deliveries.get(place.key) if wire else None
        return self.problem_of(place) or (delivery.waits if delivery else None)

    def problem_of(self, place: Place) -> ChatProblem | None:
        """What the user has to do before anything arrives in a place; mostly None."""
        wire = self._wires.get(place.link)
        if wire is None:
            return self._broken.get(place.link)
        delivery = wire.deliveries.get(place.key)
        return wire.problem or (delivery.problem if delivery else None)

    # Inside

    async def _open(self, link: Link) -> None:
        old = self._wires.pop(link.id, None)
        if old is not None:
            await old.stop()
        self._broken.pop(link.id, None)
        try:
            kind = await asyncio.to_thread(chat_app_class, link.app)
            link.title = await asyncio.to_thread(title_of, link.app)
            token = await asyncio.to_thread(stored_key, link.token_name)
            if not token:
                raise ChatRefused(
                    "The token is not in the key store any more.",
                    "Paste it again.",
                    key="token_gone",
                )
        except Exception as exc:  # noqa: BLE001 - the other links still work
            logger.warning("A chat link does not work", app=link.app, error=str(exc))
            is_known = isinstance(exc, ChatRefused)
            self._broken[link.id] = exc.problem if is_known else ChatProblem(str(exc))
            return
        self._wires[link.id] = Wire(
            link,
            kind,
            token,
            self.record,
            self._outbox,
            self.inbox,
            self.say,
            self.symbols,
        )

    async def _typing(self, place: Place) -> None:
        wire = self._wires.get(place.link)
        if wire is not None:
            await wire.app.typing(place.target)

    def _show_place(self, place: Place, wire: Wire | None) -> dict[str, Any]:
        passed = wire.passers_by.get(place.key, {}) if wire else {}
        problem, held = self.problem_of(place), self.held(place)
        waits = {"count": held.count, "why": asdict(held.problem)} if held else None
        return {
            "key": place.key,
            "id": place.id,
            "address": place.address,
            "where": place.where,
            "kind": place.kind,
            "everybody": place.everybody,
            "people": place.people,
            "collect_seconds": place.collects,
            "shows_typing": place.shows_typing,
            "passers_by": {
                known: name
                for known, (name, _) in passed.items()
                if not place.hears(known)
            },
            "problem": asdict(problem) if problem else None,
            "waits": waits,
        }

    def _link(self, link_id: str) -> Link:
        link = self.record.link(link_id)
        if link is None:
            raise NotFoundError(f"There is no link {link_id!r}")
        return link

    def _place(self, key: str) -> Place:
        place = self.record.place(key)
        if place is None:
            raise NotFoundError(f"There is no place {key!r}")
        return place


@asynccontextmanager
async def _asked(kind: type[ChatApp], token: str) -> AsyncIterator[ChatApp]:
    """The bot of ``token`` for some questions; what goes wrong is a refusal."""
    app = kind(token)
    try:
        yield app
    except KTError:
        raise
    except Exception as exc:  # noqa: BLE001 - a package may raise anything
        logger.warning("A chat app did not answer", error=str(exc))
        raise ChatRefused(
            f"The chat app did not answer ({type(exc).__name__}).",
            "Look whether this computer is online, then try again.",
            key="no_answer",
            values={"error": type(exc).__name__},
        ) from exc
    finally:
        await app.close()


async def _describe(link: Link, app: ChatApp, account: ChatAccount) -> None:
    link.account_id, link.name = account.id, account.name
    link.invite_url = account.invite_url
    link.problems = [
        asdict(p.problem if isinstance(p, ChatRefused) else ChatProblem(p))
        for p in account.problems
    ]
    link.pair_url = account.pair_url
    if account.owner_id:
        link.owner_id, link.owner_name = account.owner_id, account.owner_name
    elif not link.owner_id:
        link.code = link.code or secrets.token_hex(8)
        if not link.pair_url:
            try:
                link.pair_url = await app.pair_link(link.code)
            except Exception as exc:  # noqa: BLE001 - the code can be written by hand
                logger.warning("There is no pairing link", error=str(exc))
    if app.ids_differ:
        link.place_code = link.place_code or new_place_code()


def _pair(link: Link) -> dict[str, str] | None:
    """What the owner still has to send to the bot, and the link that does it."""
    if not link.code:
        return None
    return {"code": link.code, "url": link.pair_url.replace("{code}", link.code)}


__all__ = ["ChatDoor", "Held"]
