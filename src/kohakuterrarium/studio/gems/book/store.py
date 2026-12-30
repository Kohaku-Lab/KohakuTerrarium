"""The file of the book about the user. Every change reads it anew under a lock."""

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConflictError, NotFoundError
from kohakuterrarium.session.files import kept_path
from kohakuterrarium.studio.gems.book.model import (
    PORTRAIT,
    Line,
    Page,
    checked_due,
    checked_text,
    checked_title,
)
from kohakuterrarium.utils.file.atomic import read_json_to_change, write_json
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.file.look import one_look

BOOK_FILE = "book.json"
FORMAT = 1
# So long a line that was taken out can be put back, and so many earlier texts stay.
KEPT_S = 7 * 86400
_EARLIER = 5
_PATIENCE_S = 10.0
_LOOK_S = 0.02

Writer = dict[str, str] | None


class LineChangedError(ConflictError):
    """Somebody changed the line since its writer read it; ``line`` is what it is now."""

    def __init__(self, line: Line) -> None:
        super().__init__("Somebody changed this line in the meantime.")
        self.line = line


class UserBook:
    """What is known of the user, a page for each subject, the portrait first.

    ``pages`` holds what was read last. All methods require blocking; two writers, also
    of two processes, wait for each other. A writer is ``{id, name}`` of a Gems, or None
    for the user. Raises ``OSError`` when the file cannot be read or written.
    """

    def __init__(self, folder: Path) -> None:
        self._path = folder / BOOK_FILE
        self._mutex = threading.Lock()
        self._last = 0
        self.pages: tuple[Page, ...] = ()

    def read(self) -> tuple[Page, ...]:
        with self._mutex:
            self._load()
        return self.pages

    def add(
        self,
        page: str,
        text: Any,
        *,
        now: float,
        by: Writer = None,
        source: dict[str, str] | None = None,
        due: Any = "",
        ahead: int | None = None,
    ) -> Line:
        """A line on the page with that id or title, which is made when there is none.

        What stands there word for word already stays the line it is.
        """
        text, due = checked_text(text), checked_due(due)
        with self._changing(now):
            found = self._page(page) or self._new_page(page)
            same = [line for line in found.shown if line.text == text]
            if same and same[0].due == due:
                return same[0]
            line = Line(self._id("l"), text, now, by, source, due)
            if ahead is not None:
                line.ahead = max(0, ahead)
            found.lines.append(line)
            return line

    def change(
        self,
        line_id: str,
        *,
        now: float,
        by: Writer = None,
        source: dict[str, str] | None = None,
        text: Any = None,
        page: str | None = None,
        due: Any = None,
        ahead: int | None = None,
        was: str | None = None,
    ) -> Line:
        """Say something else in a line; what it said stays behind it.

        ``was`` is the text its writer had read: raises :class:`LineChangedError` when it
        says something else now.
        """
        with self._changing(now):
            holder, line = self._line(line_id)
            if was is not None and line.text != was:
                raise LineChangedError(line)
            before = {
                key: getattr(line, key) for key in ("text", "at", "by", "source", "due")
            }
            if text is not None:
                line.text = checked_text(text)
            if due is not None:
                line.due = checked_due(due)
            if ahead is not None:
                line.ahead = max(0, ahead)
            if (line.text, line.due) != (before["text"], before["due"]):
                line.before = [*line.before, before][-_EARLIER:]
                line.at, line.by, line.source = now, by, source
            if page is not None:
                target = self._page(page) or self._new_page(page)
                if target is not holder:
                    holder.lines.remove(line)
                    target.lines.append(line)
            return line

    def remove(self, line_id: str, *, now: float, by: Writer = None) -> Line:
        """Take a line out; it can be put back for :data:`KEPT_S`."""
        with self._changing(now):
            _page, line = self._line(line_id)
            line.removed, line.removed_by = now, by
            return line

    def restore(self, line_id: str, *, now: float) -> Line:
        with self._changing(now):
            _page, line = self._line(line_id, removed=True)
            line.removed = line.removed_by = None
            return line

    def tidy(self, now: float) -> None:
        """Forget for good what was taken out longer ago."""
        self.read()
        if any(_is_over(line, now) for page in self.pages for line in page.lines):
            with self._changing(now):
                pass

    def rename(self, page_id: str, title: Any, *, now: float) -> Page:
        with self._changing(now):
            page = next((one for one in self.pages if one.id == page_id), None)
            if page is None:
                raise NotFoundError("This page is not in the book any more.")
            page.title = checked_title(title)
            return page

    def find(self, page: str) -> Page | None:
        """The page with that id or title, as it was read last."""
        return self._page(page)

    def _forget(self, now: float) -> None:
        """Leave out what was taken out too long ago, and pages without a line."""
        pages = []
        for page in self.pages:
            page.lines = [line for line in page.lines if not _is_over(line, now)]
            if page.lines:
                pages.append(page)
        self.pages = tuple(pages)

    @contextmanager
    def _changing(self, now: float) -> Iterator[None]:
        with self._mutex, self._alone():
            self._load()
            self._forget(now)
            try:
                yield
                write_json(self._path, self._to_dict())
            except BaseException:
                self._load()
                raise

    @contextmanager
    def _alone(self) -> Iterator[None]:
        """Keep other processes with Gems of this account from writing."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        lock = FileLock(self._path.with_suffix(".lock"), brief=True)
        until = time.monotonic() + _PATIENCE_S
        while True:
            try:
                lock.acquire()
                break
            except FileLockBusy:
                if time.monotonic() >= until:
                    raise ConflictError(
                        "The book about the user is being written. Try again."
                    ) from None
            time.sleep(_LOOK_S)
        try:
            yield
        finally:
            lock.release()

    def _load(self) -> None:
        saved = read_json_to_change(self._path)
        saved = saved if isinstance(saved, dict) else {}
        self._last = int(saved.get("last") or 0)
        self.pages = tuple(Page.from_dict(one) for one in saved.get("pages") or [])
        with one_look():
            for line in (line for page in self.pages for line in page.lines):
                if line.source and line.source.get("path"):
                    line.source["path"] = kept_path(line.source["path"])

    def _to_dict(self) -> dict[str, Any]:
        return {
            "format": FORMAT,
            "last": self._last,
            "pages": [page.to_dict() for page in self.pages],
        }

    def _id(self, kind: str) -> str:
        self._last += 1
        return f"{kind}{self._last}"

    def _page(self, name: str) -> Page | None:
        wanted = " ".join(str(name).split()).casefold()
        for page in self.pages:
            if wanted in (page.id, page.title.casefold() or page.id):
                return page
        return None

    def _new_page(self, title: str) -> Page:
        if " ".join(str(title).split()).casefold() == PORTRAIT:
            page = Page(PORTRAIT)
            self.pages = (page, *self.pages)
        else:
            page = Page(self._id("p"), checked_title(title))
            self.pages = (*self.pages, page)
        return page

    def _line(self, line_id: str, removed: bool = False) -> tuple[Page, Line]:
        for page in self.pages:
            for line in page.lines:
                if line.id == line_id and (line.removed is not None) is removed:
                    return page, line
        raise NotFoundError("This line is not in the book any more.")


def _is_over(line: Line, now: float) -> bool:
    return line.removed is not None and now - line.removed > KEPT_S


__all__ = ["BOOK_FILE", "KEPT_S", "LineChangedError", "UserBook", "Writer"]
