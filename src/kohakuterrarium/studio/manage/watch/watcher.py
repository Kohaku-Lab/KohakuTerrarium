"""Hears from sessions: which of them have done something, and when to read them.

An event only marks its session as touched. After a pause :meth:`Watcher.read` looks
at the state its creatures are in then, so several events make one piece of news.
"""

import asyncio
from collections import deque
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any, Callable

from kohakuterrarium.session.files import lasting_path
from kohakuterrarium.session.store.events.carried import is_carried
from kohakuterrarium.studio.manage.targets import running
from kohakuterrarium.studio.manage.unattended import started_by, ungate
from kohakuterrarium.studio.manage.watch.listener import Listener
from kohakuterrarium.studio.manage.watch.questions import Questions
from kohakuterrarium.studio.manage.watch.read import Baseline, read_session
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.session.observers import observe_session_stores
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

HOUR_S = 3600
# A turn says that it ends a moment before its creature rests.
SHORTEST_PAUSE_S = 1
ALWAYS, ONCE = "always", "once"
_TOUCHES = frozenset({"processing_end", "processing_error", "widget"})


@dataclass
class _Heard:
    """What is known of one session it hears from."""

    baseline: Baseline = field(default_factory=Baseline)
    due: float | None = None
    title: str = ""
    runs: bool = False
    # When it made news in the last hour.
    news_at: deque[float] = field(default_factory=deque)


class Watcher:
    """The ears of one manager in the engine it works in."""

    def __init__(
        self,
        service: Any,
        engine: Any,
        listener: Listener,
        now: Callable[[], float],
        touched: Callable[[], None],
    ) -> None:
        self._service = service
        self._engine = engine
        self._listener = listener
        self._now = now
        self._touched = touched
        self._heard: dict[str, _Heard] = {}
        self._subscribed: dict[int, tuple[Any, Any]] = {}
        self._questions = Questions(engine, listener)
        self._joined: set[str] = set()
        self._regroup = False
        self._loop: asyncio.AbstractEventLoop | None = None

    def start(self) -> None:
        """Listen to every present and future session of the engine."""
        self._loop = asyncio.get_running_loop()
        stores = observe_session_stores(
            self._engine, self._store_joined, gone=self._store_gone
        )
        for session_id, store in list(stores.items()):
            self._store_joined(session_id, store)
        state = self._listener.state
        state.follows = {lasting_path(path): how for path, how in state.follows.items()}
        for path in state.follows:
            self._hear(path)
        self._engine._answerers.append(self._questions.takes)

    def stop(self) -> None:
        if self._questions.takes in self._engine._answerers:
            self._engine._answerers.remove(self._questions.takes)
        stores = self._engine._session_stores
        for listeners, own in (
            (stores._listeners, self._store_joined),
            (stores._gone_listeners, self._store_gone),
        ):
            if own in listeners:
                listeners.remove(own)
        for store, callback in self._subscribed.values():
            store.unsubscribe(callback)
        self._subscribed.clear()

    # Which sessions

    def follow(self, path: str, *, always: bool) -> None:
        """Hear from the session with that file, from what it does next."""
        path = lasting_path(path)
        if not path or path == lasting_path(self._listener.state.session_path):
            return
        follows = self._listener.state.follows
        if always or path not in follows:
            follows[path] = ALWAYS if always else ONCE
        self._hear(path)

    def unfollow(self, path: str) -> None:
        path = lasting_path(path)
        self._listener.state.follows.pop(path, None)
        self._heard.pop(path, None)

    def _hear(self, path: str) -> None:
        if path in self._heard:
            return
        heard = self._heard[path] = _Heard()
        session_id = self._session_of(path)
        if session_id is not None:
            heard.baseline.take(self._members(session_id))
            heard.runs, heard.title = True, running(self._service).get(session_id, "")

    # What comes in, from any thread

    def _store_joined(self, session_id: str, store: Any) -> None:
        if id(store) not in self._subscribed:
            callback = partial(self._event, lasting_path(store.path))
            self._subscribed[id(store)] = (store, callback)
            store.subscribe(callback)
        self._call(self._changed_graphs)

    def _store_gone(self, session_id: str, store: Any) -> None:
        known = self._subscribed.pop(id(store), None)
        if known is not None:
            store.unsubscribe(known[1])
        self._call(self._changed_graphs)

    def _event(self, path: str, _key: str, event: dict[str, Any]) -> None:
        kind = event.get("type")
        if is_carried(event):
            return
        if kind == "processing_start":
            self._call(self._begins, path)
        elif kind in _TOUCHES:
            self._call(self._touch, path)

    def _call(self, function: Callable[..., None], *args: Any) -> None:
        if self._loop is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(function, *args)

    def _changed_graphs(self) -> None:
        self._regroup = True
        self._touched()

    def _begins(self, path: str) -> None:
        session_id = self._session_of(path)
        if session_id is not None and self._is_own_start(session_id):
            self._joined.add(session_id)
            self._touched()

    def _touch(self, path: str) -> None:
        self._questions.look(self._session_of(path), self._now())
        heard = self._heard.get(path)
        if heard is not None and heard.due is None:
            heard.due = self._now() + self._pause(heard)
        self._touched()

    def _pause(self, heard: _Heard) -> float:
        """How long to collect: longer for a session that made much news lately."""
        settings = self._listener.settings
        while heard.news_at and heard.news_at[0] <= self._now() - HOUR_S:
            heard.news_at.popleft()
        over = max(0, len(heard.news_at) - int(settings.calm_wakes_per_hour) + 1)
        longest = max(settings.collect_seconds, settings.longest_collect_seconds)
        pause = min(settings.collect_seconds * 2 ** min(over, 20), longest)
        return max(pause, SHORTEST_PAUSE_S)

    def own_sessions(self) -> list[str]:
        """The running sessions that are its own: its home and those it started."""
        return [sid for sid in self._engine._session_stores if self._is_own_start(sid)]

    # What becomes of it

    def next_due(self) -> float | None:
        """When :meth:`read` has something to do."""
        times = [h.due for h in self._heard.values() if h.due is not None]
        closing = self._questions.next_due()
        if closing is not None:
            times.append(closing)
        if self._regroup or self._joined:
            times.append(self._now())
        return min(times, default=None)

    async def read(self) -> list[dict[str, Any]]:
        """The news of every session whose pause is over; closes old questions."""
        joined, self._joined = self._joined, set()
        if self._engine._shutting_down:
            self._regroup = False
            return []
        for session_id in joined:
            await ungate(self._service, session_id)
        news = []
        if self._regroup:
            self._regroup = False
            news += self._look_at_graphs()
        await self._questions.close_old(self._now())
        for path, heard in list(self._heard.items()):
            if heard.due is None or heard.due > self._now():
                continue
            heard.due = None
            news += self._read_one(path, heard)
        return news

    def read_now(self, path: str) -> list[dict[str, Any]]:
        """The news of one session it hears from, without waiting for its pause."""
        heard = self._heard.get(lasting_path(path))
        return self._read_one(lasting_path(path), heard) if heard is not None else []

    def _read_one(self, path: str, heard: _Heard) -> list[dict[str, Any]]:
        session_id = self._session_of(path)
        if session_id is None:
            return []
        found = read_session(
            self._service,
            session_id,
            heard.baseline,
            self._listener.settings.quote_chars,
        )
        for entry in found:
            entry.update(at=self._now(), path=path)
            if entry["wake"]:
                heard.news_at.append(self._now())
            if (
                entry["kind"] != "asks"
                and self._listener.state.follows.get(path) == ONCE
            ):
                self.unfollow(path)
        return found

    def _look_at_graphs(self) -> list[dict[str, Any]]:
        """Follow creatures through merges and splits; tell which sessions stopped."""
        stopped = []
        for path, heard in list(self._heard.items()):
            session_id = self._session_of(path)
            if session_id is not None:
                heard.runs = True
                heard.title = running(self._service).get(session_id, heard.title)
            moved = self._follow_moved(path, heard)
            if session_id is not None or not heard.runs:
                continue
            heard.runs, heard.due = False, None
            if moved:
                self.unfollow(path)
                continue
            entry = {"kind": "stopped", "wake": False, "text": ""}
            entry["session"] = normalize_session_stem(Path(path))
            entry |= {"title": heard.title, "at": self._now(), "path": path}
            stopped.append(entry)
            if self._listener.state.follows.get(path) == ONCE:
                self.unfollow(path)
        return stopped

    def _follow_moved(self, path: str, heard: _Heard) -> bool:
        """Follow the creatures of a session that are in another one now."""
        moved = False
        for creature_id in heard.baseline.ended:
            creature = self._engine._creatures.get(creature_id)
            store = creature and self._engine._session_stores.get(creature.graph_id)
            place = lasting_path(store.path) if store else ""
            if place in ("", path, lasting_path(self._listener.state.session_path)):
                continue
            moved = True
            if place not in self._heard:
                self.follow(
                    place, always=self._listener.state.follows.get(path) == ALWAYS
                )
                there = self._heard[place]
                there.baseline.ended.update(heard.baseline.ended)
                there.due = self._now() + self._pause(heard)
        return moved

    def _session_of(self, path: str) -> str | None:
        for session_id, store in self._engine._session_stores.items():
            if lasting_path(store.path) == path:
                return session_id
        return None

    def _members(self, session_id: str) -> list[Any]:
        return [c for c in self._engine.list_creatures() if c.graph_id == session_id]

    def _is_own_start(self, session_id: str) -> bool:
        store = self._engine._session_stores.get(session_id)
        return store is not None and started_by(store).get("id") == self._listener.id


__all__ = ["ALWAYS", "ONCE", "Watcher"]
