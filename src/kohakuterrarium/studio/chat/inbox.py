"""What was heard and is not answered yet: collected, handed on, tried again."""

import asyncio
from typing import Any, Awaitable, Callable, Protocol

from kohakuterrarium.studio.chat.record import MINE, ChatRecord, Heard, Place
from kohakuterrarium.studio.chat.texts import LIMIT, SORRY, language_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

DAY_S = 86400
# When a turn that failed is tried again; the last one repeats.
RETRY_S = (300, 1800, 7200)
NOT_TAKEN_S = 60
# The sign that somebody writes lasts five seconds in some apps.
TYPING_EVERY_S = 4.5
# People who keep writing get their answer after this time at the latest.
LONGEST_COLLECT_S = 60


class Clock(Protocol):
    def now(self) -> float: ...

    async def wait_until(self, at: float, changed: asyncio.Event) -> None: ...


class Resident(Protocol):
    """The creature behind a door."""

    @property
    def figure(self) -> str:
        """Its look; stickers of that one are its first choice."""

    async def hear(self, place: Place, heard: Heard) -> bool:
        """Take what was heard; whether that opens a turn that is told about.

        ``heard.begun`` is set when its session has the messages already, and only
        the answer is missing. An error means that it was not taken.
        """


class Inbox:
    """Everything heard in the places of one door."""

    def __init__(
        self,
        record: ChatRecord,
        resident: Resident,
        clock: Clock,
        typing: Callable[[Place], Awaitable[None]],
        say: Callable[..., Any],
    ) -> None:
        self._record = record
        self._resident = resident
        self._clock = clock
        self._typing = typing
        self._say = say
        # Until when somebody is writing in a place.
        self._writing: dict[str, float] = {}
        # Whether the answers wait for a model that does not answer.
        self._silent = False
        self._changed = asyncio.Event()
        self._loop_task: asyncio.Task | None = None
        self._tasks: set[asyncio.Task] = set()

    def start(self) -> None:
        """Hand on again what had no answer when this process began."""
        for heard in self._record.heard:
            heard.handed = False
        self._loop_task = asyncio.create_task(self._run(), name="chat_inbox")

    async def stop(self) -> None:
        tasks = [*self._tasks, *([self._loop_task] if self._loop_task else [])]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def add(self, place: Place, message: dict[str, Any], seen: str) -> None:
        """Keep one message; those of one place close together become one.

        ``seen`` is the last message of the place that is dealt with from now on.
        """
        heard = next(
            (
                h
                for h in self._record.heard
                if h.place == place.key and not h.handed and not h.begun and not h.tries
            ),
            None,
        )
        if heard is None:
            key = f"chat:{place.key}/{message['id']}"
            heard = Heard(key=key, place=place.key, since=self._clock.now())
            self._record.heard.append(heard)
        heard.messages.append(message)
        heard.last = self._clock.now()
        self._writing.pop(place.key, None)
        place.saw(seen)
        self._record.save()
        self._changed.set()

    def writing(self, place: Place, seconds: float) -> None:
        """Somebody who is heard is writing on."""
        self._writing[place.key] = self._clock.now() + seconds
        self._changed.set()

    def correct(
        self, place: Place, message_id: str, text: str, symbols: list[dict[str, Any]]
    ) -> bool:
        """Put a new text in the place of one that was not handed on yet."""
        for heard in self._record.heard:
            if heard.place != place.key or heard.handed or heard.begun:
                continue
            for message in heard.messages:
                if message["id"] == message_id:
                    message["text"], message["symbols"] = text, symbols
                    self._record.save()
                    return True
        return False

    def began(self, key: str) -> None:
        """The session has these messages now."""
        for heard in self._record.heard:
            if heard.key == key:
                heard.handed = heard.begun = True

    def read(self) -> None:
        """The creature has read all that its session has."""
        for heard in self._record.heard:
            place = self._record.place(heard.place)
            if heard.begun and place is not None:
                place.has_read(heard.messages[-1]["id"])

    def ended(
        self,
        *,
        failed: bool,
        with_user: bool = True,
        money: dict[str, str] | None = None,
    ) -> None:
        """A turn is over; one ``with_user`` answered everything that had begun.

        ``money`` is the limit that ended it, which waits for the user and not for time.
        """
        for heard in [h for h in self._record.heard if h.begun and h.handed]:
            if not failed:
                self._record.heard.remove(heard)
                continue
            self._say_sorry(heard, money)
            wait = DAY_S if money else RETRY_S[min(heard.tries, len(RETRY_S) - 1)]
            heard.tries += 1
            heard.handed, heard.again_at = False, self._clock.now() + wait
        if not failed:
            self._record.outage = []
            waiting = [h for h in self._record.heard if h.begun and h.tries]
            for heard in waiting:
                # A turn with the user has read what failed before; else it is time.
                if with_user:
                    self._record.heard.remove(heard)
                else:
                    heard.again_at = self._clock.now()
        self._changed.set()

    def silent(self, silent: bool) -> None:
        """The running turn waits for its model, or goes on; it answers by itself."""
        self._silent = silent
        if silent:
            for heard in self._record.heard:
                if heard.begun and heard.handed:
                    self._say_sorry(heard)

    def _say_sorry(self, heard: Heard, money: dict[str, str] | None = None) -> None:
        """Tell those who wait for an answer, once until one worked again."""
        place = self._record.place(heard.place)
        told = f"{heard.place}#limit" if money else heard.place
        if place is None or told in self._record.outage:
            return
        if place.kind != MINE and not any(m["to_bot"] for m in heard.messages):
            return
        self._record.outage.append(told)
        link = self._record.link(place.link)
        words = " ".join(message["text"] for message in heard.messages)
        lang = language_of(words, link.language if link else "")
        text = LIMIT[lang].format(**money) if money else SORRY[lang]
        kind = "limit" if money else "sorry"
        self._say(text, to=[place.key], source=f"{kind}:{heard.key}:{heard.tries}")

    def cut(self) -> None:
        """KT stopped before it was answered; it is handed on again at once."""
        for heard in self._record.heard:
            if heard.begun and heard.handed:
                heard.handed, heard.again_at = False, self._clock.now()
        self._changed.set()

    def done(self, heard: Heard) -> None:
        """Nothing is left to answer, as for a command of KT."""
        if heard in self._record.heard:
            self._record.heard.remove(heard)
            self._record.save()

    def not_taken(self, heard: Heard) -> None:
        """The creature did not take it; it is handed on again after a while."""
        if heard.handed:
            heard.handed, heard.again_at = False, self._clock.now() + NOT_TAKEN_S
            self._changed.set()

    def forget(self, place_key: str) -> None:
        self._record.heard = [h for h in self._record.heard if h.place != place_key]

    async def _run(self) -> None:
        while True:
            self._changed.clear()
            now, times = self._clock.now(), []
            for heard in list(self._record.heard):
                if heard.handed:
                    continue
                due = heard.again_at or self._collected_at(heard)
                if due <= now:
                    self._start(self._hand(heard))
                else:
                    times.append(due)
            await self._clock.wait_until(min(times, default=now + DAY_S), self._changed)

    def _collected_at(self, heard: Heard) -> float:
        """When nothing more is waited for.

        In a group that is a fixed time after the first message; in one's own place
        a short one after the last, and after the other side has stopped writing.
        """
        place = self._record.place(heard.place)
        if place is None:
            return heard.since
        if place.kind != MINE:
            return heard.since + place.collects
        quiet = max(heard.last + place.collects, self._writing.get(place.key, 0))
        return min(quiet, heard.since + max(LONGEST_COLLECT_S, place.collects))

    async def _hand(self, heard: Heard) -> None:
        place = self._record.place(heard.place)
        if heard.handed or place is None:
            return
        heard.handed = True
        self._record.save()
        try:
            opens_turn = await self._resident.hear(place, heard)
        except Exception as exc:  # noqa: BLE001 - it is handed on again
            logger.warning("A chat message was not taken", error=str(exc))
            self.not_taken(heard)
            return
        if not opens_turn:
            self.done(heard)
        else:
            self.show_typing(
                place, lambda: heard.handed and heard in self._record.heard
            )

    def show_typing(self, place: Place, working: Callable[[], bool]) -> None:
        """Let the place see that an answer is written, as long as ``working``."""
        if place.shows_typing:
            self._start(self._show_typing(place, working))

    async def _show_typing(self, place: Place, working: Callable[[], bool]) -> None:
        while working():
            try:
                if not self._silent:
                    await self._typing(place)
            except Exception as exc:  # noqa: BLE001 - only a nicety
                logger.debug("Typing was not shown", error=str(exc))
            await asyncio.sleep(TYPING_EVERY_S)

    def _start(self, work: Any) -> None:
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)


__all__ = ["Clock", "Inbox", "RETRY_S", "Resident"]
