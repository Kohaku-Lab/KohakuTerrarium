"""Copies of the files of KT as a kill at any moment would leave them."""

import shutil
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import kohakuterrarium.studio.sessions.live.registry as registry
from kohakuterrarium.session.store.events.flush import EventFlushPipeline
from kohakuterrarium.session.vault.held import HeldWrites

from tests.helpers.sessions.live_copy import copy_of_live

_LOGS = "logs"
# Held by the running KT, and nothing a process that begins would read.
_NOT_COPIED = shutil.ignore_patterns("*.lock", "*-lock", "*-shm", ".kt-index.*", _LOGS)


class Moments:
    """The folder ``home`` after each commit to a file in it.

    The writer stands still while a copy is made, and so does another thread that wants
    one, so ``copies[n]`` is what a kill leaves between the write ``n`` and the next one.
    """

    def __init__(self, home: Path, monkeypatch) -> None:
        self.home = home
        self.copies: list[Path] = []
        # What was written each time, for the message of a failure.
        self.wrote: list[str] = []
        # What somebody outside had seen, with the number of copies there were then.
        self._seen: list[tuple[int, object]] = []
        self._into: Path | None = None
        self._one_at_a_time = threading.Lock()
        # Whether rows are committed as they are written, not some of them together.
        self.one_by_one = False
        # The same for events: a commit that another row asks for may come between any two.
        self.each_event = False
        opened = HeldWrites.open

        def watched(writes, vault) -> None:
            opened(writes, vault)
            vault.batch = self._watched(writes, vault)

        soon, at_once = HeldWrites.soon, HeldWrites.at_once
        monkeypatch.setattr(HeldWrites, "open", watched)

        def soon_or_now(writes):
            now = self.one_by_one and not writes.holding
            return (at_once if now else soon)(writes)

        monkeypatch.setattr(HeldWrites, "soon", soon_or_now)
        appended = EventFlushPipeline.appended

        def appended_now(gate, count=1, *, now=False) -> None:
            appended(gate, count, now=now or self.each_event)

        monkeypatch.setattr(EventFlushPipeline, "appended", appended_now)
        for name in ("add", "update", "remove"):
            monkeypatch.setattr(registry.LiveSessions, name, self._after(name))

    def _after(self, name: str):
        act = getattr(registry.LiveSessions, name)

        def acted(live, *args, **options):
            done = act(live, *args, **options)
            self._written(f"live list: {name}")
            return done

        return acted

    def _watched(self, writes: HeldWrites, vault):
        batch = vault.batch

        def waiting() -> dict[str, list[bytes]]:
            tables = writes.opened_tables().items()
            return {name: table.waiting_keys() for name, table in tables}

        @contextmanager
        def watched() -> Iterator:
            within, before = vault.in_batch(), waiting()
            with batch() as opened:
                yield opened
            if within:
                return
            after = waiting()
            named = [
                f"{name}: {', '.join(map(bytes.decode, gone))}"
                for name, keys in before.items()
                if (gone := [key for key in keys if key not in after[name]])
            ]
            if named:
                self._written("; ".join(named))

        return watched

    def _written(self, what: str) -> None:
        with self._one_at_a_time:
            if self._into is not None:
                copy = self._into / str(len(self.copies))
                copy_of_live(self.home, copy, ignore=_NOT_COPIED)
                self.copies.append(copy)
                self.wrote.append(what)

    def begin(self, into: Path) -> None:
        """Copy to ``into`` from now on, and forget the copies made before."""
        self.copies, self.wrote, self._seen, self._into = [], [], [], into
        self._written("begin")

    def end(self) -> None:
        self._into = None

    def saw(self, what: object) -> None:
        """Somebody outside knows ``what`` now: no later kill may lose it."""
        self._seen.append((len(self.copies), what))

    def known_at(self, moment: int) -> list:
        return [what for copies, what in self._seen if copies <= moment + 1]

    def go_back(self, copy: Path) -> None:
        """Make ``home`` what is in ``copy``."""
        for one in self.home.rglob("*"):
            kept = _LOGS in one.parts or _NOT_COPIED(str(one.parent), [one.name])
            if one.is_file() and not kept:
                one.unlink()
        shutil.copytree(copy, self.home, dirs_exist_ok=True)
