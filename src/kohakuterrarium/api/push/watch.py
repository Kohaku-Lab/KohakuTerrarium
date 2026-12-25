"""Follows the sessions of one account and tells its devices what comes up and what is over."""

import asyncio
from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.push.devices import PushDevice
from kohakuterrarium.api.push.items import (
    ENDED,
    GEMS,
    OUTSIDE,
    STOPPED_BY_USER,
    TOLD,
    WAITS,
    Item,
    Read,
    end_id,
    outside_items,
    read_items,
    told_items,
)
from kohakuterrarium.api.push.notices import SUMMARY, closing, opening, topic_of
from kohakuterrarium.api.push.told import Known, Told
from kohakuterrarium.api.routes.persistence.lists.open_sessions import (
    refreshed_open_list,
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
_ANSWER_SECONDS = 5.0
# By which switch of a device each kind goes.
_WANTS = {WAITS: "waiting", ENDED: "ended", TOLD: "told"}
# After these many seconds a message that did not go out is tried again.
AGAIN_SECONDS = (5, 30, 120, 600)


class AccountWatch:
    """Runs as long as the account has a device."""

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
        # Whether nobody looked yet at what is there.
        self._is_new = True
        self.task = asyncio.create_task(self._run(), name="push")

    def wake(self) -> None:
        """Look at the sessions, pages and devices at once."""
        self._wake.set()

    async def stop(self) -> None:
        self._news.stop()
        tasks = [self.task, *self._sending.values()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _run(self) -> None:
        if (kept := await run_in_io_executor(self._told.load)) is not None:
            self._known, self._asked = kept
            self._is_new = False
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
                    self._is_new = True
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
        if service is None:
            self._news.stop()
        else:
            self._news.follow(service)
        directory = None if service is None else directory_of(service)
        if service is None or (directory is not None and directory.asleep):
            # Nothing goes on; the start of the node is heard, and all of it is news.
            self._is_new = False
            return BEAT_SECONDS
        read = await self._read(service)
        now = self._clock()
        self._take(read, now)
        if any(known.told and not known.over for known in self._known.values()):
            await self._push.pages.meet(self.user)
        self._note_seen()
        waits = [BEAT_SECONDS, *self._drop_missing(read, now, devices)]
        waits.append(await self._tell(service, read, devices, now))
        await run_in_io_executor(self._told.save, self._known, self._asked)
        self._is_new = False
        return max(0.0, min(waits))

    async def _read(self, service: Any) -> Read:
        folders = self._push.folders_of(self.user)
        kept = await refreshed_open_list(service, folders, self.user)
        read = read_items(kept.since("")["rows"], self._asked)
        symbionts = await self._managers("symbiont_keeper")
        gems = await self._managers("gem_keeper")
        read.items.update(outside_items(symbionts or []))
        told, times = told_items(gems or [], self._asked)
        read.items.update(told)
        kept = {} if gems is not None else self._asked
        read.asked.update({row: at for row, at in kept.items() if row.startswith(GEMS)})
        read.asked.update(times)
        # Those that could not be read may still have something.
        lists = ((OUTSIDE, symbionts), (GEMS, gems))
        unread = tuple(row for row, found in lists if found is None)
        rows = {known.item.row for known in self._known.values()}
        unclear = {row for row in rows if unread and row.startswith(unread)}
        return replace(read, unclear=read.unclear | unclear)

    async def _managers(self, keeper: str) -> list[dict[str, Any]] | None:
        """The agents of one kind that manage KT; None when they cannot be asked now."""
        try:
            return await self._push.managers_of(self.user, keeper)
        except Exception as exc:  # noqa: BLE001 - the sessions are told all the same
            logger.debug("Managers could not be asked", kind=keeper, error=str(exc))
            return None

    def _take(self, read: Read, now: float) -> None:
        self._asked = read.asked
        for id, item in read.items.items():
            self._missing.pop(id, None)
            known = self._known.get(id)
            if known is None:
                # What was there before the first look is no news.
                since = item.since or (0.0 if self._is_new else now)
                known = self._known[id] = Known(item, since)
            known.item = item
            known.over = known.over or item.how == STOPPED_BY_USER

    def _note_seen(self) -> None:
        """What asks nothing is over once somebody has its session before them."""
        for known in self._known.values():
            if known.item.kind != WAITS and self._is_read(known.item):
                known.over = True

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
        wait = BEAT_SECONDS
        for known in self._known.values():
            who = [device for device in devices if self._is_news(known, device)]
            if known.over or known.item.id not in read.items or not who:
                continue
            rests = now - known.since
            if known.item.kind != WAITS and rests < SETTLE_SECONDS:
                wait = min(wait, SETTLE_SECONDS - rests)
            else:
                due.append((known, who))
        if not due:
            return wait
        pages = await self._push.pages.look(self.user)
        for known, who in due:
            item = known.item
            at_it = any(here.is_read(item.names) for here in pages)
            if at_it and item.kind != WAITS:
                known.over = True
                continue
            in_front = {here.device for here in pages if here.front}
            known.seen += [device.id for device in who if device.id in in_front]
            # Somebody has the question before them; they may still leave without an answer.
            others = [d for d in who if d.id not in in_front and not at_it]
            said = await self._said(service, item, others)
            for device in others:
                known.told.append(device.id)
                self._send(item.id, device, opening(item, device, said), urgent=True)
        return wait

    @staticmethod
    def _is_news(known: Known, device: PushDevice) -> bool:
        # A device of before does not say whether it wants what is new since.
        wanted = device.wants.get(_WANTS[known.item.kind], True)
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
        for wait in (*AGAIN_SECONDS, None):
            sent = await self._push.send(
                device, text, topic=topic_of(id), urgent=urgent
            )
            if sent.again is None or wait is None:
                return
            await asyncio.sleep(max(wait, sent.again))


__all__ = ["AccountWatch"]
