"""One Gem at the book about the user: what it reads there, and what it writes."""

import asyncio
from collections.abc import Callable, Collection
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConflictError, KTError, NotFoundError
from kohakuterrarium.modules.plugin.creature import ELSEWHERE, MemoryNote
from kohakuterrarium.studio.gems.book import told
from kohakuterrarium.studio.gems.book.model import PORTRAIT
from kohakuterrarium.studio.gems.book.store import UserBook
from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.gems.rhythm.times import local, zone_of
from kohakuterrarium.studio.manage.caller import Outcome
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class BookHand:
    """``others`` gives the ids of the other Gems that live here now."""

    def __init__(
        self,
        book: UserBook,
        gem: Gem,
        now: Callable[[], float],
        others: Callable[[], Collection[str]],
    ) -> None:
        self._book = book
        self._gem = gem
        self._now = now
        self._others = others
        # What the wake that runs was told: until when, and of which days.
        self._handed: tuple[float, list[str]] | None = None

    async def look(self) -> None:
        """Read what others wrote since, without what was taken out long ago."""
        try:
            await asyncio.to_thread(self._book.tidy, self._now())
        except (ConflictError, OSError) as exc:
            logger.warning("The book about the user cannot be read", error=str(exc))

    def in_view(self) -> str:
        """The part of the system prompt that the book gives."""
        return told.always_in_view(self._book.pages)

    def kept(self) -> MemoryNote:
        """The whole book as a note, for plugins that read what the Gem has noted."""
        pages = self._book.pages
        at = max((line.at for page in pages for line in page.lines), default=0.0)
        return MemoryNote(
            "the book about its user", told.whole(pages), ELSEWHERE, at, True
        )

    async def at_wake(self, own_time: bool) -> list[str]:
        """What is new in the book, and at a time of its own the days that come soon."""
        await self.look()
        state, now = self._gem.state, self._now()
        today = local(now, zone_of(self._gem.settings.timezone)).date()
        pages, lines, marks = self._book.pages, [], []
        since = now if state.book_seen is None else state.book_seen
        if new := told.news(pages, self._gem.id, since):
            lines += ["\nNew in the book about your user:", *new]
        if own_time:
            soon = told.coming(pages, self._gem.id, self._others(), today)
            fresh = [one for one in soon if one[0] not in state.days_told]
            marks = [mark for mark, _words in fresh]
            if fresh:
                lines += ["\nDays that come, from the book about your user:"]
                lines += [words for _mark, words in fresh]
        self._handed = (now, marks)
        return lines

    def has_heard(self) -> None:
        """The wake is over that was told this."""
        if self._handed is None:
            return
        state = self._gem.state
        state.book_seen, marks = self._handed
        today = f"{local(self._now(), zone_of(self._gem.settings.timezone)):%Y-%m-%d}"
        kept = [one for one in state.days_told if one.split()[1] >= today]
        state.days_told = [*kept, *marks]
        self._handed = None

    async def call(self, args: dict[str, Any]) -> Outcome:
        """Carry out one call of ``kt_book``."""
        try:
            return Outcome(await asyncio.to_thread(self._do, args))
        except (KTError, OSError, TypeError, ValueError) as exc:
            return Outcome(str(exc), failed=True)

    def _do(self, args: dict[str, Any]) -> str:
        page, text, line = (
            str(args.get(key) or "").strip() for key in ("page", "text", "line")
        )
        book, now = self._book, self._now()
        by = {"id": self._gem.id, "name": self._gem.name}
        days = {}
        if args.get("due") is not None:
            days["due"] = args["due"]
        if args.get("ahead") is not None:
            days["ahead"] = int(args["ahead"])
        if line and args.get("out"):
            book.remove(line, now=now, by=by)
            return f"{line} is out of the book."
        if line:
            changed = book.change(
                line,
                now=now,
                by=by,
                source=self._source(),
                text=text or None,
                page=page or None,
                **days,
            )
            return f"{changed.id}: {changed.text}"
        if text:
            added = book.add(
                page or PORTRAIT, text, now=now, by=by, source=self._source(), **days
            )
            return f"{added.id}: {added.text}"
        return self._read(page)

    def _read(self, name: str) -> str:
        pages = [page for page in self._book.read() if page.shown]
        titles = "; ".join(page.title or PORTRAIT for page in pages) or "none yet"
        if not name:
            return f"Pages: {titles}"
        page = self._book.find(name)
        if page is None or not page.shown:
            raise NotFoundError(f"The book has no page {name!r}. Pages: {titles}")
        return told.page_text(page, zone_of(self._gem.settings.timezone))

    def _source(self) -> dict[str, str] | None:
        """The conversation it is in: its own."""
        path = self._gem.state.session_path
        if not path:
            return None
        name = normalize_session_stem(Path(path))
        return {"path": path, "name": name, "title": self._gem.name}


__all__ = ["BookHand"]
