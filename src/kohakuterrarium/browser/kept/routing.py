"""Which session a page of a shared browser belongs to, and the events of each."""

import asyncio
import time
from collections import deque
from collections.abc import Callable

from kohakuterrarium.browser.driver.protocol import (
    DialogDriver,
    DownloadDriver,
    EventSink,
    LaunchedProcesses,
    PageDriver,
)

# How long a window that a page asked for may be awaited, and a page its owner.
MATCH_S = 5.0
EVENTS_KEPT = 50
Event = Callable[[EventSink], None]


class Routing:
    """The event sink of one shared browser.

    A page belongs to the session that opened it, or whose page opened it. Until
    that is known its events wait; a tab the user opened by hand stays theirs.
    """

    def __init__(self) -> None:
        self._sinks: set[EventSink] = set()
        self._owners: dict[PageDriver, EventSink] = {}
        self._waiting: dict[PageDriver, tuple[float, list[Event]]] = {}
        # Windows that were asked for and did not come yet, and the reverse.
        self._due: deque[tuple[float, EventSink]] = deque()
        self._early: deque[tuple[float, EventSink]] = deque()
        self._opening = 0
        self.lost = False

    def join(self, sink: EventSink) -> None:
        """``sink`` takes part in the browser until it is forgotten."""
        self._sinks.add(sink)

    def pages_of(self, sink: EventSink) -> list[PageDriver]:
        return [page for page, owner in self._owners.items() if owner is sink]

    def unowned(self) -> list[PageDriver]:
        return list(self._waiting)

    def give(self, page: PageDriver, sink: EventSink) -> None:
        """``page`` belongs to ``sink`` from now on, which hears what happened on it."""
        if page in self._owners:
            return
        _, events = self._waiting.pop(page, (0.0, [lambda to: to.page_opened(page)]))
        self._owners[page] = sink
        for event in events:
            event(sink)

    def forget(self, sink: EventSink) -> None:
        """``sink`` has no part in the browser any more."""
        self._sinks.discard(sink)
        for page in self.pages_of(sink):
            del self._owners[page]
        self._due = deque(entry for entry in self._due if entry[1] is not sink)
        self._early = deque(entry for entry in self._early if entry[1] is not sink)

    def opening(self) -> None:
        """A session opens a page itself; pages are not matched until that is over."""
        self._opening += 1

    def opened(self) -> None:
        self._opening -= 1
        for page in list(self._waiting):
            self._match(page)

    # ── what the driver tells ────────────────────────────────────────

    def launch_started(self, processes: LaunchedProcesses) -> None:
        """The browser itself is looked after by whoever launched it."""

    def notice(self, text: str) -> None:
        """No notice comes from the driver."""

    def page_opened(self, page: PageDriver) -> None:
        if page in self._owners or page in self._waiting:
            return
        self._waiting[page] = (time.monotonic(), [lambda to: to.page_opened(page)])
        # whoever opened it is told right after this event, if there is one
        asyncio.get_running_loop().call_soon(self._match, page)

    def popup_opened(self, opener: PageDriver, page: PageDriver) -> None:
        owner = self._owners.get(opener)
        if owner is None:
            return
        if not _take(self._due, owner):
            self._early.append((time.monotonic(), owner))
        self.give(page, owner)
        owner.popup_opened(opener, page)

    def window_opening(self, page: PageDriver) -> None:
        owner = self._owners.get(page)
        if owner is None:
            return
        owner.window_opening(page)
        if _take(self._early, owner):
            return
        self._due.append((time.monotonic(), owner))
        for lone in list(self._waiting):
            self._match(lone)

    def page_closed(self, page: PageDriver) -> None:
        self._waiting.pop(page, None)
        owner = self._owners.pop(page, None)
        if owner is not None:
            owner.page_closed(page)

    def dialog_opened(self, page: PageDriver, dialog: DialogDriver) -> None:
        self._tell(page, lambda to: to.dialog_opened(page, dialog))

    def download_started(self, page: PageDriver, download: DownloadDriver) -> None:
        self._tell(page, lambda to: to.download_started(page, download))

    def navigation_started(self, page: PageDriver, url: str | None = None) -> None:
        self._tell(page, lambda to: to.navigation_started(page, url))

    def disconnected(self) -> None:
        self.lost = True
        for sink in list(self._sinks):
            sink.disconnected()

    def _tell(self, page: PageDriver, event: Event) -> None:
        owner = self._owners.get(page)
        if owner is not None:
            event(owner)
        elif page in self._waiting and len(self._waiting[page][1]) < EVENTS_KEPT:
            self._waiting[page][1].append(event)

    def _match(self, page: PageDriver) -> None:
        """Give a page without an opener to the session that asked for a window."""
        if self._opening or page not in self._waiting:
            return
        _drop_old(self._due)
        if self._due and time.monotonic() - self._waiting[page][0] < MATCH_S:
            self.give(page, self._due.popleft()[1])


def _drop_old(entries: deque[tuple[float, EventSink]]) -> None:
    while entries and time.monotonic() - entries[0][0] >= MATCH_S:
        entries.popleft()


def _take(entries: deque[tuple[float, EventSink]], sink: EventSink) -> bool:
    """Take the oldest entry of ``sink`` out, if there is one."""
    _drop_old(entries)
    for entry in entries:
        if entry[1] is sink:
            entries.remove(entry)
            return True
    return False
