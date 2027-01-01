"""How a Gem is spoken to from chat apps, and what of its life is told there."""

import asyncio
import time
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import KTError
from kohakuterrarium.core.agent.observability import open_text
from kohakuterrarium.core.given.part import part_of
from kohakuterrarium.core.given.unseen import agent_sees, agent_senses
from kohakuterrarium.core.incoming.readers import OTHERS
from kohakuterrarium.llm.media.reference import session_media_path
from kohakuterrarium.session.files import kept_path
from kohakuterrarium.studio.chat.conversation import (
    Conversation,
    HasRead,
    Said,
    TurnOver,
)
from kohakuterrarium.studio.chat.door import ChatDoor, Held
from kohakuterrarium.studio.chat.record import MINE, Heard, Link, Place
from kohakuterrarium.studio.gems.places.asked import (
    ASKED_CHARS,
    answered,
    take_unanswered,
)
from kohakuterrarium.studio.gems.places.deeds import carry_out
from kohakuterrarium.studio.gems.places.pictures import symbol_parts
from kohakuterrarium.studio.gems.rhythm.times import local, zone_of
from kohakuterrarium.studio.gems.talk.ways import (
    YOUR_USER,
    way_name,
    way_of,
    ways_page,
)
from kohakuterrarium.studio.manage.caller import Outcome, Post, Reach
from kohakuterrarium.studio.manage.letters import LETTER_CHARS
from kohakuterrarium.studio.manage.look import cut
from kohakuterrarium.studio.persistence.resume.folders import require_here
from kohakuterrarium.studio.voice.files import words_of_file
from kohakuterrarium.terrarium.session.event_copy import comparable_event
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.studio.gems.host.gem import LivingGem

logger = get_logger(__name__)

# A message older than this is given with its time.
LATE_S = 300
LOOK_AGAIN_S = 3600
AGAIN = "!again"
_NO_MARKS = str.maketrans("()（）", "[][]")
# How often a place gets more of an answer that is being written.
WRITES_EVERY_S = 0.6
# Events after which the conversation is read on.
TELLING = frozenset(
    {
        "user_input",
        "user_input_injected",
        "text_chunk",
        "assistant_message",
        "processing_end",
    }
)
GO_ON = (
    "[KT] The answer to the last message was cut off, so its writer waits for it. "
    "Answer it now."
)


class GemPlaces:
    """Reads the conversation of a Gem for its door, and hears for it."""

    def __init__(self, gem: "LivingGem", clock: Any, reach: Reach) -> None:
        self._gem = gem
        self._clock = clock
        self._reach = reach
        # Groups where somebody has asked the Gem and it has not read that yet.
        self._asked_from: set[str] = set()
        # The emoji it put on a message of the user in this turn.
        self._put = ""
        self.door = ChatDoor(gem.folder.path / "chat", self, clock)
        self._changed = asyncio.Event()
        self._task: asyncio.Task | None = None
        self._store: Any = None
        # Where its creature waits when the service of its model does not answer.
        self._outage: Any = None
        self._turns: set[asyncio.Task] = set()
        # How far the session was read by this process.
        self._reading = asyncio.Lock()
        self._conversation: Conversation | None = None
        self._path = ""
        self._read_to: int | None = None
        self._last_ts = 0.0
        # The events read last that carry that time, without their numbers.
        self._last: list[dict[str, Any]] = []
        # Shows an answer while it is written, and whether the log has more by now.
        self._along: asyncio.Task | None = None
        self._is_behind = False

    @property
    def figure(self) -> str:
        return self._gem.gem.look

    # Life

    def start(self) -> None:
        if self.door.is_used:
            self._begin()

    def _begin(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(
                self._live(), name=f"gem_places_{self._gem.gem.id}"
            )

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is None:
            return
        tasks = [task, *self._turns, *([self._along] if self._along else [])]
        for one in tasks:
            one.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._listen(None)
        self._watch(None)
        await self.door.stop()

    async def delete(self) -> None:
        """Forget every link and token; the Gem has been stopped."""
        await self.door.delete()

    def look(self) -> None:
        """Something may have been said."""
        self._changed.set()

    async def add_link(self, app: str, token: str, language: str = "") -> Link:
        """Link a bot; what was said before is not sent to its places."""
        if not self.door.is_used:
            self.door.record.position = {"ts": time.time(), "waiting": []}
        link = await self.door.add_link(app, token, language)
        self._begin()
        return link

    # Reading what was said

    async def _live(self) -> None:
        await self._read_on()
        await self.door.start()
        while True:
            self._changed.clear()
            times = [self._clock.now() + LOOK_AGAIN_S]
            try:
                await self._read_on()
                self._write_along()
                self._tell_wait()
                times += self._tell_results()
            except Exception:  # noqa: BLE001 - the next look may do better
                logger.exception("What a Gems said was not read", gem=self._gem.name)
            await self._clock.wait_until(min(times), self._changed)

    async def _read_on(self) -> None:
        """Hand everything said since the last time to the door."""
        async with self._reading:
            self._is_behind = False
            creature = self._gem.session.creature
            store = creature.agent.session_store if creature is not None else None
            self._listen(store)
            self._watch(creature.agent.outage if creature is not None else None)
            if store is None:
                return
            path, since, after = store.kept_path, self._read_to, 0.0
            position = self.door.record.position
            if path != self._path:
                read = await asyncio.to_thread(kept_path, position.get("path") or "")
                since = position.get("event") if path == read else None
                if self._conversation is None:
                    self._conversation = Conversation()
                if since is None or self._path:
                    since, after = None, self._last_ts or position.get("ts", 0)
            agent = creature.agent.config.name
            events = await store.run(store.get_events, agent, since)
            self._path = path
            self._read_to = max((e.get("event_id") or 0 for e in events), default=since)
            if after:
                events = self._not_read(events, after)
            if not events:
                return
            for found in self._conversation.read(events):
                self._pass_on(found, Path(store.path), live=self._last_ts > 0)
            last_ts = events[-1].get("ts") or 0
            same = [comparable_event(e) for e in events if e.get("ts") == last_ts]
            self._last = same + (self._last if last_ts == self._last_ts else [])
            self._last_ts = last_ts
            if self._conversation.settled:
                position.update(self._conversation.settled, path=path)
                self.door.record.save()

    def _write_along(self) -> None:
        """Show answers while they are written, as long as a turn is for the user."""
        wanted = self._conversation is not None and self._conversation.with_user
        if wanted and self.door.readers():
            if self._along is None or self._along.done():
                self._along = asyncio.create_task(self._show_answers())
        elif self._along is not None:
            self._along.cancel()
            self._along = None

    async def _show_answers(self) -> None:
        """A text that two looks have found growing is worth to be shown."""
        before = ""
        while True:
            await asyncio.sleep(WRITES_EVERY_S)
            text = self._written()
            if before and text != before and text.startswith(before):
                self.door.writes(text)
            before = text

    def _written(self) -> str:
        creature = self._gem.session.creature
        if creature is None or self._is_behind or self._reading.locked():
            return ""
        text = self._conversation.written(open_text(creature.agent))
        # The reaction says it already.
        return "" if self._put and _bare(text) == self._put else text

    def _not_read(
        self, events: list[dict[str, Any]], after: float
    ) -> list[dict[str, Any]]:
        """What another file has that was not read in the one before.

        Its numbers are others, so the time decides, and at the very time of the
        last event read, what the event says.
        """
        known = self._last if after == self._last_ts else None
        return [
            event
            for event in events
            if (ts := event.get("ts") or 0) > after
            or (ts == after and known and comparable_event(event) not in known)
        ]

    def _pass_on(
        self, found: Said | HasRead | TurnOver, session: Path, *, live: bool
    ) -> None:
        """``live``: it has happened in this process, so a stop was the user's."""
        if isinstance(found, HasRead):
            self.door.inbox.read()
            return
        if isinstance(found, TurnOver):
            self._put = ""
            self.door.wrote()
            if found.stopped and not live:
                self.door.inbox.cut()
            else:
                self.door.inbox.ended(
                    failed=found.failed, with_user=found.with_user, money=found.money
                )
            return
        key, again, _ = found.key.partition(AGAIN)
        came_from = key.removeprefix("chat:").rpartition("/")[0] if key else ""
        if found.by_user:
            # The place of the user's last words; empty for KT.
            self.door.record.position["user_in"] = came_from
        if key:
            self.door.inbox.began(key)
        is_put = self._put and _bare(found.text) == self._put
        if is_put and not (found.by_user or found.files):
            # The reaction has said it.
            return
        if not again:
            self.door.say(
                found.text,
                source=f"{self._path}:{found.event}",
                user=found.by_user,
                not_to=came_from,
                quiet=found.quiet,
                files=self._local_files(found.files, session),
            )

    def _local_files(self, addresses: tuple[str, ...], session: Path) -> list[str]:
        """The files of pictures that the Gem has made or shown."""
        files = []
        for address in addresses:
            try:
                path = session_media_path(address, session_path=session)
                named = path is None or address.startswith("file:")
                path = path or Path(address)
                if named:
                    require_here(session, name=str(path))
                    if self._reach.refuses(str(path)):
                        continue
                if path.is_absolute() and path.is_file():
                    files.append(str(path))
            except (KTError, OSError, ValueError) as exc:
                logger.debug("A picture was not found", error=str(exc))
        return list(dict.fromkeys(files))

    def _listen(self, store: Any) -> None:
        """Be told when the session that is loaded now has something new."""
        if store is self._store:
            return
        if self._store is not None:
            self._store.unsubscribe(self._heard_event)
        self._store = store
        if store is not None:
            self._loop = asyncio.get_running_loop()
            store.subscribe(self._heard_event)

    def _watch(self, outage: Any) -> None:
        """Be told when the creature that is loaded now waits for its model."""
        if outage is self._outage:
            return
        if self._outage is not None:
            self._outage.watchers.discard(self.look)
        self._outage = outage
        if outage is not None:
            outage.watchers.add(self.look)

    def _tell_wait(self) -> None:
        """Who waits for an answer learns once that the model does not give one."""
        told = self._outage.told() if self._outage is not None else None
        self.door.inbox.silent(told is not None and not told["who"])

    def _heard_event(self, _key: str, event: dict[str, Any]) -> None:
        if event.get("type") in TELLING:
            self._is_behind = True
            self._loop.call_soon_threadsafe(self._changed.set)

    # Results

    def told(self, result: dict[str, Any]) -> None:
        """The Gem tells the user something; it is sent when it may ring."""
        if self.door.record.mine():
            self.door.record.position.setdefault("waiting", []).append(result["id"])
            self.door.record.save()
            self.look()

    def _tell_results(self) -> list[float]:
        """Send the results that may ring now; when the others may."""
        waiting = self.door.record.position.get("waiting", [])
        if not waiting:
            return []
        now, later = self._clock.now(), []
        for result in self._gem.folder.results:
            if result["id"] not in waiting:
                continue
            if self._gem.desk.is_over(result):
                continue
            if result["ring_at"] > now:
                later.append(result)
                continue
            self.door.say(
                result["text"],
                source=_source(result),
                files=result.get("files"),
            )
        self.door.record.position["waiting"] = [result["id"] for result in later]
        self.door.record.save()
        return [result["ring_at"] for result in later]

    # Hearing, for the door

    async def hear(self, place: Place, heard: Heard) -> bool:
        """The user's own places are the chat with the Gem; a group writes letters."""
        if place.kind != MINE:
            await self._write_down(place, heard)
            self._letter(place, heard)
            if any(message["to_bot"] for message in heard.messages):
                self._asked_from.add(place.key)
            return False
        self._saw_results()
        creature = await self._gem.session.ready()
        if not agent_senses(creature.agent).sound:
            await self._write_down(place, heard)
        await self._read_on()
        if heard not in self.door.record.heard:
            return True
        heard.handed = True
        key, content = heard.key, self._content(place, heard, creature.agent)
        if heard.begun:
            key, content = f"{key}{AGAIN}{heard.tries}", GO_ON
        way = way_of(self.door, place)
        turn = asyncio.create_task(self._turn(creature.agent, content, key, heard, way))
        self._turns.add(turn)
        turn.add_done_callback(self._turns.discard)
        return True

    async def _write_down(self, place: Place, heard: Heard) -> None:
        """Keep the words of voice messages with them, as far as a model for speech is
        there. An app that wrote them down itself has them as the text."""
        link = self.door.record.link(place.link)
        for message in () if heard.begun else heard.messages:
            for file in message["files"]:
                if message["text"] or not file["path"] or "words" in file:
                    continue
                words = await words_of_file(
                    Path(file["path"]),
                    user_id=self._reach.user_id,
                    here=[self._gem.gem.name, message["author"], place.where],
                    language=link.language if link and link.language != "en" else "",
                )
                if words is not None:
                    file["words"] = words
        self.door.record.save()

    async def _turn(
        self, agent: Any, content: Any, key: str, heard: Heard, way: dict[str, Any]
    ) -> None:
        """Give the creature the user's words, like those typed in KT."""
        inbox = self.door.inbox
        try:
            ran = await agent.inject_input(
                content, source="chat", pending_id=key, way=way
            )
        except Exception as exc:  # noqa: BLE001 - what was not taken is given again
            logger.warning("A turn from a chat app failed", error=str(exc))
            await self._read_on()
            inbox.not_taken(heard)
            return
        await self._read_on()
        if ran and not heard.begun:
            inbox.done(heard)

    def _letter(self, place: Place, heard: Heard) -> None:
        place.has_read(heard.messages[-1]["id"])
        owner = self.door.record.owner_in(place)
        line = partial(self._line, owner)
        lines = [*self._came_late(place), *map(line, heard.messages)]
        symbols = [one for message in heard.messages for one in _symbols(message)]
        names = dict.fromkeys(_plain_name(one["author"]) for one in heard.messages)
        asked = [message for message in heard.messages if message["to_bot"]]
        text = "\n".join(lines)
        if len(text) > LETTER_CHARS:
            # What is left of a message whose beginning is gone is nobody's line.
            text = f"  …{text[-LETTER_CHARS:]}"
        link = self.door.record.link(place.link)
        self._gem.hear(
            {
                "kind": "message",
                "wake": True,
                "place": place.address,
                "session": place.address,
                "title": f"{link.title} {place.where}".strip(),
                "path": "",
                "creature": ", ".join(names),
                "text": text,
                "asked_by": list(
                    dict.fromkeys(_plain_name(one["author"]) for one in asked)
                ),
                "asked": "\n".join(cut(line(one), ASKED_CHARS) for one in asked),
                "user_asks": all(one["author_id"] == owner for one in asked),
                **({"symbols": symbols} if symbols else {}),
            }
        )

    def _line(self, owner_id: str, message: dict[str, Any]) -> str:
        """A message of a group: only KT writes at the beginning of a line, and round
        brackets there."""
        is_user = bool(owner_id) and message["author_id"] == owner_id
        marks = [YOUR_USER] * is_user + ["to you"] * message["to_bot"]
        beside = f" ({', '.join(marks)})" if marks else ""
        words = "\n  ".join(self._words(message).splitlines())
        return f"{_plain_name(message['author'])}{beside}: {words}"

    def unanswered(self, *, stopped: bool) -> list[dict[str, Any]]:
        """News of groups where somebody spoke to it and its last turn sent nothing.

        A turn that the user ``stopped`` is not followed by any.
        """
        news = take_unanswered(self._gem.gem.state)
        return [] if stopped else [one for one in news if self._is_group(one)]

    def _is_group(self, entry: dict[str, Any]) -> bool:
        """Whether a piece of news is of a place that is there and has others in it."""
        if entry["room"]:
            return self._gem.desk.rooms.has(entry["place"])
        place = self.door.find(entry["place"])
        return place is not None and place.kind != MINE

    def at_work(self) -> None:
        """The Gem reads its letters now; who asked it something sees that."""
        keys, self._asked_from = self._asked_from, set()
        for key in keys:
            if (place := self.door.record.place(key)) is not None:
                self.door.inbox.show_typing(place, self._gem.is_busy)

    def _content(
        self, place: Place, heard: Heard, agent: Any
    ) -> str | list[dict[str, Any]]:
        """The user's messages as one, with pictures and files attached."""
        seeing = agent_sees(agent)
        words = [self._words(message, seeing=seeing) for message in heard.messages]
        # A command of KT stands alone.
        said = "".join(words[:1])
        late = [] if heard.begun or said.startswith("/") else self._came_late(place)
        text = "\n".join(filter(None, [*late, *words]))
        symbols = [one for message in heard.messages for one in _symbols(message)]
        shown = symbol_parts(agent, symbols)
        paths = [
            Path(file["path"])
            for message in heard.messages
            for file in message["files"]
            if file["path"]
        ]
        if not (paths or shown):
            return text
        return [
            {"type": "text", "text": text},
            *shown,
            *(part_of(path).to_dict() for path in paths),
        ]

    def _words(self, message: dict[str, Any], *, seeing: bool = False) -> str:
        """``seeing``: the pictures of its emoji and stickers are shown as well."""
        words = [
            f'[{one["author"]} put {one["emoji"]} on your message "{one["to"]}"]'
            for one in message.get("reactions") or []
        ]
        if message["text"]:
            words.append(_explained(message, seeing=seeing))
        for file in message["files"]:
            words.append(f"[file: {file['path'] or file['name'] + ', not loaded'}]")
            if file.get("words"):
                words.append(
                    f"[what is said in it, written down by KT:] {file['words']}"
                )
        text = "\n".join(words)
        if self._clock.now() - message["at"] < LATE_S:
            return text
        return f"[{self._moment(message['at'])}] {text}"

    def _came_late(self, place: Place) -> list[str]:
        """What the creature wrote in ``place`` was read only now; said once."""
        since, place.came_late = place.came_late, 0
        if held := self.door.held(place):
            place.held_told = True
            return [f"[{self._held_words(held)}]"]
        if not since:
            return []
        when = self._moment(since)
        return [f"[What you wrote here since {when} could not be sent before now.]"]

    def tell_held(self) -> list[str]:
        """What it wrote and waits in KT, by place; each one is said once."""
        lines = []
        for place in self.door.record.places:
            held = self.door.held(place)
            if held is not None and not place.held_told:
                place.held_told = True
                name = way_name(self.door, place)
                lines.append(f"\n{name}: {self._held_words(held)}")
        return lines

    def _held_words(self, held: Held) -> str:
        return (
            f"What you wrote there since {self._moment(held.since)} waits in KT "
            f"({held.count}) and is sent as soon as that is possible. {held.problem.text}"
        )

    def _moment(self, at: float) -> str:
        return f"{local(at, zone_of(self._gem.gem.settings.timezone)):%a %H:%M}"

    def _saw_results(self) -> None:
        """Who writes in a place has seen the results that were sent there."""
        results = self._gem.folder.results
        for result in list(results):
            if not result["opened"] and self.door.has_sent(_source(result)):
                results.opened(result["id"], now=self._clock.now())

    # For the tools and words of the Gem

    def page(self) -> str:
        """Every way it is reached, with what is possible there."""
        return ways_page(self.door)

    def ways(self, news: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The ways of the letters among ``news`` that came from a place."""
        ways: dict[str, dict[str, Any]] = {}
        for entry in news:
            place = self.door.find(entry["place"]) if entry.get("place") else None
            if place is None:
                continue
            way = ways.setdefault(place.key, way_of(self.door, place))
            asked_by = entry.get("asked_by") or entry.get("askers")
            if place.kind == MINE or not asked_by:
                continue
            others = way[OTHERS]
            is_first = not others["asked"]
            others["asked"] += asked_by
            asks = bool(entry.get("user_asks"))
            others["user"] = asks and (is_first or others["user"])
        return list(ways.values())

    async def post(self, address: str, post: Post) -> Outcome | None:
        """Do something in the place ``address``, or in the one where the user is.

        ``None`` when there is no such place.
        """
        await self._read_on()
        if address != "user":
            place = self.door.find(address)
        else:
            user_in = self.door.record.position.get("user_in")
            place = self.door.last_of_mine()
            if user_in:
                place = self.door.record.place(user_in) or place
            if place is None or user_in == "":
                return Outcome(
                    "Your user is in KT, where an answer is text, files and inline UI. "
                    "To do it in a chat place, name that place.",
                    failed=True,
                )
        if place is None:
            return None
        before = self.door.last_out
        outcome = await carry_out(self.door, place, post)
        if not outcome.failed or self.door.last_out > before:
            answered(self._gem.gem.state, place.address)
            self._gem.save()
        if post.react and place.kind == MINE and not outcome.failed:
            self._put = _bare(post.react)
        return outcome


def _plain_name(name: str) -> str:
    """The name of a person on one line, without the brackets of a mark of KT."""
    return " ".join(name.translate(_NO_MARKS).split())


def _symbols(message: dict[str, Any]) -> list[dict[str, Any]]:
    return message.get("symbols") or []


def _explained(message: dict[str, Any], *, seeing: bool) -> str:
    """The text, with what a symbol shows where its picture is not seen."""
    text = message["text"]
    for symbol in _symbols(message):
        token, about = symbol["token"], symbol["about"]
        if about and not (seeing and symbol["view"]):
            text = text.replace(token, f"{token} ({about})", 1)
    return text


def _bare(emoji: str) -> str:
    """An emoji without the sign that asks for its coloured form."""
    return emoji.replace("\ufe0f", "").strip()


def _source(result: dict[str, Any]) -> str:
    return f"result:{result['id']}"


__all__ = ["GemPlaces"]
