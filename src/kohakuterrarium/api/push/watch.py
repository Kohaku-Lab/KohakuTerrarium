"""Follows the sessions of one account and tells its devices what comes up and what is over."""

import asyncio
from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.given.inbox import given_to
from kohakuterrarium.api.push.devices import PushDevice
from kohakuterrarium.api.push.items import (
    ENDED,
    GEMS,
    GIVEN,
    OUTSIDE,
    STOPPED_BY_USER,
    TOLD,
    WAITS,
    WORKS,
    Item,
    Read,
    end_id,
    given_items,
    is_elsewhere,
    outside_items,
    read_items,
    told_items,
    waiting_in,
)
from kohakuterrarium.api.push.notices import SUMMARY, closing, opening, topic_of
from kohakuterrarium.api.push.told import Kept, Known, Told, latest
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routes.persistence.lists.open_sessions import (
    refreshed_open_list,
    saved_open_rows,
)
from kohakuterrarium.studio.node.sessions.here import ask_here, directory_of
from kohakuterrarium.studio.node.sessions.news import SessionNews
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.api.push.push import Push

logger = get_logger(__name__)

# The sessions are read when they have news, and so often without any.
BEAT_SECONDS = 30.0
# At least this long between two readings.
NEWS_SECONDS = 0.5
# So long a session rests before its turn has ended, and a question is away before it is over.
SETTLE_SECONDS = 2.0
# What only a file says may run in another server, which has so long to tell it first.
OTHERS_SECONDS = 5.0
_ANSWER_SECONDS = 5.0
# So long a turn runs before a device is told that it does.
WORKS_SECONDS = 20.0
# By which switch of a device each kind goes.
_WANTS = {
    WAITS: "waiting",
    ENDED: "ended",
    TOLD: "told",
    GIVEN: "given",
    WORKS: "works",
}
# What does not end by being seen.
_STAND = (WAITS, WORKS)
# After these many seconds a message that did not go out is tried again.
AGAIN_SECONDS = (5, 30, 120, 600)


# What other servers look after: by item the id of the server and what it knows.
_Others = dict[str, tuple[str, Known]]


def _by_item(running: list[Kept]) -> _Others:
    """Who looks after each item; the server its session runs in, if one says so."""
    found: _Others = {}
    for kept in running:
        for id, known in kept.known.items():
            if id not in found or known.item.here:
                found[id] = kept.by, known
    return found


class AccountWatch:
    """Runs as long as the account has a device.

    Several servers of one KT share its devices. Each item is looked after by one of
    them: the one its session runs in, else the one that already does.
    """

    def __init__(
        self, push: "Push", user: int | None, told: Told, clock: Callable[[], float]
    ) -> None:
        self._push = push
        self.user = user
        self._told = told
        self._clock = clock
        self._wake = asyncio.Event()
        self._news = SessionNews(self.wake, self.wake)
        self._known: dict[str, Known] = {}
        self._asked: dict[str, str] = {}
        # Since when an item is missing in the list.
        self._missing: dict[str, float] = {}
        # What is being sent, by item and device.
        self._sending: dict[tuple[str, str], asyncio.Task] = {}
        # What no push service has accepted yet.
        self._unsent: set[tuple[str, str]] = set()
        # Held while the files are read or written, and what waits for it to write.
        self._files = asyncio.Lock()
        self._writing: set[asyncio.Task] = set()
        self._begin()
        self.task = asyncio.create_task(self._run(), name="push")

    def _begin(self) -> None:
        """What is there from now on is news, and nothing of before."""
        # Whether nobody looked yet at what is there.
        self._is_new = True
        self._began = self._clock()
        # The questions of before that a node which was not up could not tell.
        self._old: frozenset[str] = frozenset()

    def wake(self) -> None:
        """Look at the sessions, pages and devices at once."""
        self._wake.set()

    async def stop(self) -> None:
        self._news.stop()
        tasks = [self.task, *self._sending.values()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await asyncio.gather(*self._writing)
        await run_in_io_executor(self._told.close)

    async def _run(self) -> None:
        while True:
            self._wake.clear()
            wait = BEAT_SECONDS
            try:
                devices = await self._push.devices_of(self.user)
                if devices:
                    wait = await self._look(devices)
                else:
                    self._news.stop()
                    self._known, self._asked, self._missing = {}, {}, {}
                    self._begin()
                    async with self._files:
                        await run_in_io_executor(self._told.forget)
                    # One that was switched on meanwhile is looked after here.
                    if not self._wake.is_set():
                        return
            except Exception:  # noqa: BLE001 - the next look may do better
                logger.exception("Devices were not told of the sessions")
            await asyncio.sleep(NEWS_SECONDS)
            try:
                await asyncio.wait_for(self._wake.wait(), wait)
            except asyncio.TimeoutError:
                pass

    async def _look(self, devices: list[PushDevice]) -> float:
        """Read the sessions and tell the devices; in how many seconds to look again."""
        service = self._push.service_of(self.user)
        if service is not None:
            self._news.follow(service)
        else:
            # Nothing goes on; the start of the node is heard.
            self._news.stop()
        async with self._files:
            running, left = await run_in_io_executor(self._told.look)
            self._take_over(left)
        others = _by_item(running)
        if left or (self._is_new and running):
            # Somebody looked before, and what they do not know is news.
            self._is_new, self._began, self._old = False, 0.0, frozenset()
        elsewhere = latest(kept.asked for kept in running)
        given = await self._given()
        directory = directory_of(service) if service is not None else None
        asleep = directory is not None and directory.asleep
        # One that starts tells when it knows what it runs.
        starts = directory is not None and not asleep and not directory.is_current
        told = [one for one in self._known.values() if one.item.kind != GIVEN]
        rests = asleep and all(one.over for one in told)
        if service is not None and not starts and not rests:
            read = await self._read(service, asleep, elsewhere)
        else:
            await self._note_old()
            rows = frozenset(one.item.row for one in told)
            read = Read({}, frozenset(), rows, dict(self._asked))
        read.items.update(given)
        now = self._clock()
        self._share(read, others)
        self._take(read, now, others)
        # What only another server knows stays with it.
        self._asked = {
            row: at
            for row, at in read.asked.items()
            if row in self._asked or at != elsewhere.get(row)
        }
        everyone = [*self._known.values(), *(known for _, known in others.values())]
        if any(known.told and not known.over for known in everyone):
            await self._push.pages.meet(self.user)
        self._note_seen(others)
        waits = [BEAT_SECONDS, *self._drop_missing(read, now, devices)]
        waits.append(await self._tell(service, read, devices, now))
        await self._write_down()
        self._is_new = False
        return max(0.0, min(waits))

    async def _write_down(self) -> None:
        """Keep what the devices were told, for the server after this one.

        What no push service has accepted yet is not in it, so that it is told then.
        """
        async with self._files:
            told = {
                (id, device) for id, one in self._known.items() for device in one.told
            }
            self._unsent &= told
            known = {
                id: replace(
                    one,
                    told=[d for d in one.told if (id, d) not in self._unsent],
                    seen=[*one.seen],
                )
                for id, one in self._known.items()
            }
            try:
                await run_in_io_executor(self._told.save, known, dict(self._asked))
            except Exception as exc:  # noqa: BLE001 - the next time may do better
                logger.warning("What devices were told is not kept", error=str(exc))

    async def _note_old(self) -> None:
        """Take the first look in the files, while the node is not up."""
        if self._is_new:
            folders = self._push.folders_of(self.user)
            self._old = await run_in_persistence_executor(
                lambda: waiting_in(folders.index().stored())
            )
            self._is_new = False

    async def _given(self) -> dict[str, Item]:
        """The copies that other accounts gave this one."""
        if self.user is None:
            return {}
        return given_items(await run_in_io_executor(given_to, self.user))

    async def _read(
        self, service: Any, asleep: bool, elsewhere: dict[str, str]
    ) -> Read:
        """What there is now; ``elsewhere`` is what other servers know of ``asked``.

        Of a node that is asleep only the files are read, so that it sleeps on.
        """
        folders = self._push.folders_of(self.user)
        asked = latest([self._asked, elsewhere])
        if asleep:
            rows = await saved_open_rows(service, folders, self.user)
            symbionts = gems = None
        else:
            listed = await refreshed_open_list(service, folders, self.user)
            rows = listed.since("")["rows"]
            symbionts = await self._managers("symbiont_keeper")
            gems = await self._managers("gem_keeper")
        read = read_items(rows, asked)
        read.items.update(outside_items(symbionts or []))
        told, times = told_items(gems or [], asked)
        read.items.update(told)
        kept = {} if gems is not None else asked
        read.asked.update({row: at for row, at in kept.items() if row.startswith(GEMS)})
        read.asked.update(times)
        # Those that could not be read may still have something.
        lists = ((OUTSIDE, symbionts), (GEMS, gems))
        unread = tuple(row for row, found in lists if found is None)
        rows = {known.item.row for known in self._known.values()}
        unclear = {row for row in rows if unread and row.startswith(unread)}
        unclear |= {GEMS + gem["id"] for gem in gems or () if is_elsewhere(gem)}
        return replace(read, unclear=read.unclear | unclear)

    async def _managers(self, keeper: str) -> list[dict[str, Any]] | None:
        """The agents of one kind that manage KT; None when they cannot be asked now."""
        try:
            return await self._push.managers_of(self.user, keeper)
        except Exception as exc:  # noqa: BLE001 - the sessions are told all the same
            logger.debug("Managers could not be asked", kind=keeper, error=str(exc))
            return None

    def _take_over(self, left: list[Kept]) -> None:
        """Go on with what servers that ended looked after."""
        for kept in left:
            self._known = {**kept.known, **self._known}
        self._asked = latest([self._asked, *(kept.asked for kept in left)])

    def _share(self, read: Read, others: _Others) -> None:
        """Take what runs here now, with what others told of it, and leave them theirs."""
        for id, (by, theirs) in others.items():
            known, item = self._known.get(id), read.items.get(id)
            here = item is not None and item.here
            if known is None:
                if here:
                    told, seen = [*theirs.told], [*theirs.seen]
                    self._known[id] = replace(theirs, told=told, seen=seen)
            elif theirs.item.kind != WAITS and (known.over or theirs.over):
                if theirs.over and theirs.item.at >= known.item.at:
                    # Its server takes the notifications away.
                    known.over, known.told = True, []
            elif not here and (theirs.item.here or by < self._told.id):
                del self._known[id]
                self._missing.pop(id, None)

    def _take(self, read: Read, now: float, others: _Others) -> None:
        for id, item in read.items.items():
            self._missing.pop(id, None)
            known = self._known.get(id)
            if known is None and id in others:
                continue
            if known is not None and known.item.asks and item.at > known.item.at:
                # The turn went on with the answer, and has ended for good.
                known = None
            if known is None:
                since = item.since or (0.0 if self._was_there(item) else now)
                known = self._known[id] = Known(item, since)
            known.item = item
            known.over = known.over or item.asks or item.how == STOPPED_BY_USER

    def _was_there(self, item: Item) -> bool:
        """Whether an item is from before the first look, and so no news."""
        if item.kind == ENDED:
            return item.at < self._began
        return self._is_new or item.id in self._old

    def _note_seen(self, others: _Others) -> None:
        """What is news is over once somebody has its session before them.

        That a turn runs is told a device again each time its page is left.
        """
        for id, (_, theirs) in others.items():
            if id not in self._known and theirs.told and not theirs.over:
                if theirs.item.kind not in _STAND and self._is_read(theirs.item):
                    self._known[id] = replace(theirs, told=[*theirs.told])
        front = self._in_front()
        for known in self._known.values():
            if known.item.kind == WORKS:
                known.told = [id for id in known.told if id not in front]
            elif known.item.kind != WAITS and self._is_read(known.item):
                known.over = True

    def _in_front(self) -> set[str]:
        return {here.device for here in self._push.pages.now(self.user) if here.front}

    def _is_read(self, item: Item) -> bool:
        return any(here.is_read(item.names) for here in self._push.pages.now(self.user))

    def _drop_missing(
        self, read: Read, now: float, devices: list[PushDevice]
    ) -> list[float]:
        """Close what is over and forget what is gone; when the next one may be."""
        waits = []
        for id, known in list(self._known.items()):
            if id not in read.items and not self._may_come_back(known.item, read):
                gone = now - self._missing.setdefault(id, now)
                if gone < SETTLE_SECONDS:
                    waits.append(SETTLE_SECONDS - gone)
                else:
                    known.over = True
                    del self._known[id], self._missing[id]
            if known.over:
                self._close(known, devices)
        return waits

    @staticmethod
    def _may_come_back(item: Item, read: Read) -> bool:
        """Whether an item that is not in the list may still stand."""
        if item.row in read.unclear:
            return True
        if item.kind != ENDED or item.row not in read.rows:
            return False
        # It stays news while its session rests, until somebody asks for something else.
        asked = read.asked.get(item.row)
        return asked is None or item.id == end_id(item.row, asked)

    def _close(self, known: Known, devices: list[PushDevice]) -> None:
        id, told, known.told = known.item.id, known.told, []
        pages = self._push.pages.now(self.user)
        for device in devices:
            if device.id not in told:
                continue
            # A page takes its own notifications away.
            if not any(here.front and here.device == device.id for here in pages):
                self._send(id, device, closing(id, device), urgent=False)
            elif (task := self._sending.get((id, device.id))) is not None:
                task.cancel()

    async def _tell(
        self, service: Any, read: Read, devices: list[PushDevice], now: float
    ) -> float:
        """Tell those devices that do not know yet; in how many seconds to look again."""
        due: list[tuple[Known, list[PushDevice]]] = []
        wait, front = BEAT_SECONDS, self._in_front()
        for known in self._known.values():
            who = [device for device in devices if self._is_news(known, device)]
            if known.item.kind == WORKS:
                who = [device for device in who if device.id not in front]
            if known.over or known.item.id not in read.items or not who:
                continue
            rests, needed = now - known.since, 0.0
            if not known.item.here:
                needed = OTHERS_SECONDS
            elif known.item.kind != WAITS:
                needed = WORKS_SECONDS if known.item.kind == WORKS else SETTLE_SECONDS
            if rests < needed:
                wait = min(wait, needed - rests)
            else:
                due.append((known, who))
        if not due:
            return wait
        pages = await self._push.pages.look(self.user)
        for known, who in due:
            item = known.item
            at_it = any(here.is_read(item.names) for here in pages)
            if at_it and item.kind not in _STAND:
                known.over = True
                continue
            in_front = {here.device for here in pages if here.front}
            if item.kind != WORKS:
                known.seen += [device.id for device in who if device.id in in_front]
            # Somebody has the question before them; they may still leave without an answer.
            held = at_it and item.kind == WAITS
            others = [d for d in who if d.id not in in_front and not held]
            said = await self._said(service, item, others)
            for device in others:
                known.told.append(device.id)
                away = self._push.is_of_another(device)
                text = opening(item, device, said, away=away)
                self._unsent.add((item.id, device.id))
                self._send(item.id, device, text, urgent=item.kind != WORKS)
        return wait

    @staticmethod
    def _is_news(known: Known, device: PushDevice) -> bool:
        # A device of before does not say whether it wants what is new since; a browser
        # rings for every message, so that a turn runs is told only who asks for it.
        kind = known.item.kind
        wanted = device.wants.get(_WANTS[kind], kind != WORKS)
        knows = device.id in known.told or device.id in known.seen
        return wanted and not knows and device.since <= known.since

    async def _said(self, service: Any, item: Item, devices: list[PushDevice]) -> str:
        """The beginning of the answer; empty when nobody shows it or it is not known here."""
        if item.how != "completed" or not any(d.wants.get("preview") for d in devices):
            return ""
        asked = {"name": item.names[0], "creature": item.who, "limit": SUMMARY * 2}
        try:
            answer = ask_here(service, "sessions.last_said", **asked)
            return await asyncio.wait_for(answer, _ANSWER_SECONDS)
        except Exception as exc:  # noqa: BLE001 - the notification says less
            logger.debug("An answer could not be read", error=str(exc))
            return ""

    def _send(self, id: str, device: PushDevice, text: bytes, *, urgent: bool) -> None:
        """Send ``text`` in the background instead of what was on its way about the same."""
        key = id, device.id
        if (before := self._sending.get(key)) is not None:
            before.cancel()
        task = asyncio.create_task(self._deliver(id, device, text, urgent))
        self._sending[key] = task

        def ended(task: asyncio.Task) -> None:
            if self._sending.get(key) is task:
                del self._sending[key]

        task.add_done_callback(ended)

    async def _deliver(
        self, id: str, device: PushDevice, text: bytes, urgent: bool
    ) -> None:
        def accepted() -> None:
            if (id, device.id) in self._unsent:
                self._unsent.discard((id, device.id))
                # A task of its own: this one may be cancelled by the next message.
                written = asyncio.create_task(self._write_down())
                self._writing.add(written)
                written.add_done_callback(self._writing.discard)

        how = {"topic": topic_of(id), "urgent": urgent, "accepted": accepted}
        for wait in (*AGAIN_SECONDS, None):
            sent = await self._push.send(device, text, **how)
            if sent.again is None or wait is None:
                return
            await asyncio.sleep(max(wait, sent.again))


__all__ = ["AccountWatch"]
