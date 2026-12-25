"""Hears from sessions: which of them have done something, and when to read them.

An event only marks its session as touched. After a pause :meth:`Watcher.read` looks
at the state its creatures are in then, so several events make one piece of news.
"""

import asyncio
from collections import deque
from collections.abc import Collection
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any, Callable

from kohakuterrarium.errors import ConflictError
from kohakuterrarium.session.files import lasting_path
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.run_state import (
    LIFECYCLE_KEY,
    STOP_USER,
    read_lifecycle,
    stop_reason,
)
from kohakuterrarium.session.store.events.carried import is_carried
from kohakuterrarium.studio.manage.afar import link
from kohakuterrarium.studio.manage.unattended import started_by, ungate
from kohakuterrarium.studio.manage.views import SessionView, running_here, sessions
from kohakuterrarium.studio.manage.watch.ears import add_ear, remove_ear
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
# How long to wait when nobody can tell what other machines run.
ASK_AGAIN_S = 15
ALWAYS, ONCE = "always", "once"
_TOUCHES = frozenset({"processing_end", "processing_error", "widget"})


@dataclass
class _Heard:
    """What is known of one session it hears from."""

    baseline: Baseline = field(default_factory=Baseline)
    due: float | None = None
    title: str = ""
    runs: bool = False
    # Whether a part of it was on another machine when it was last seen.
    far: bool = False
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
        self._questions = Questions(service, engine, listener)
        self._joined: set[str] = set()
        # The files of sessions elsewhere in which a turn began.
        self._begun: set[str] = set()
        # The files of sessions that the manager itself stops.
        self._ending: set[str] = set()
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
            heard = self._hear(path)
            if (told := state.told_elsewhere.get(path)) and not heard.runs:
                heard.baseline, heard.far = Baseline.from_dict(told), True
                self._touch(path)
        add_ear(self._engine, self)
        self._engine._answerers.append(self._questions.takes)

    def stop(self) -> None:
        remove_ear(self._engine, self)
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

    def follow(
        self, path: str, *, always: bool, view: SessionView | None = None
    ) -> None:
        """Hear from the session with that file, from what it does next.

        ``view`` shows it as it is now; without one it is looked for on this computer.
        """
        path = lasting_path(path)
        if not path or path == lasting_path(self._listener.state.session_path):
            return
        follows = self._listener.state.follows
        if always or path not in follows:
            follows[path] = ALWAYS if always else ONCE
        self._hear(path, view)

    def unfollow(self, path: str, *, ends: bool = False) -> None:
        """Hear from it no more; ``ends``: the manager itself stops the session now."""
        path = lasting_path(path)
        if ends:
            self._ending.add(path)
        self._listener.state.follows.pop(path, None)
        self._listener.state.told_elsewhere.pop(path, None)
        self._heard.pop(path, None)

    def _hear(self, path: str, view: SessionView | None = None) -> _Heard:
        if path in self._heard:
            return self._heard[path]
        heard = self._heard[path] = _Heard()
        if view is None:
            view = next(iter(running_here(self._engine, [path]).values()), None)
        if view is not None:
            heard.baseline.take(view.members)
            self._seen(path, heard, view)
        return heard

    def _seen(self, path: str, heard: _Heard, view: SessionView) -> None:
        """Note what a running session looks like and what was told of it."""
        heard.runs, heard.title, heard.far = True, view.title, view.far
        if path in self._listener.state.follows:
            told = self._listener.state.told_elsewhere
            if view.far:
                told[path] = heard.baseline.to_dict()
            else:
                told.pop(path, None)

    def heard_elsewhere(self, paths: Collection[str] | None, *, began: bool) -> None:
        """A turn began, or something else happened, in sessions on other machines."""
        if paths is None:
            paths = [path for path, heard in self._heard.items() if heard.far]
        for path in self._heard.keys() & set(paths):
            if began:
                self._begun.add(path)
                self._touched()
            else:
                self._touch(path)

    # What comes in, from any thread

    def _store_joined(self, session_id: str, store: Any) -> None:
        self._ending.discard(lasting_path(store.path))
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
        self._ending.discard(path)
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

    async def own_sessions(self) -> list[SessionView]:
        """The running sessions that are its own: its home and those it started."""
        own = self._listener.id
        views = await sessions(self._service)
        return [view for view in views if view.started_by.get("id") == own]

    # What becomes of it

    def next_due(self) -> float | None:
        """When :meth:`read` has something to do."""
        times = [h.due for h in self._heard.values() if h.due is not None]
        closing = self._questions.next_due()
        if closing is not None:
            times.append(closing)
        if self._regroup or self._joined or self._begun:
            times.append(self._now())
        return min(times, default=None)

    async def read(self) -> list[dict[str, Any]]:
        """The news of every session whose pause is over; closes old questions."""
        joined, self._joined = self._joined, set()
        begun, self._begun = self._begun, set()
        if self._engine._shutting_down:
            self._regroup = False
            return []
        for session_id in joined:
            await ungate(self._service, session_id)
        for path in begun:
            await self._ungate_elsewhere(path)
        news = []
        if self._regroup:
            self._regroup = False
            news += self._look_at_graphs()
        await self._questions.close_old(self._now())
        for path, heard in list(self._heard.items()):
            if heard.due is None or heard.due > self._now():
                continue
            heard.due = None
            try:
                view = await self._view_of(path)
                if view is None and heard.far and heard.runs:
                    view = await self._view_if_back(path)
            except ConflictError:
                heard.due = self._now() + ASK_AGAIN_S
                continue
            if self._heard.get(path) is not heard:
                continue
            if view is not None:
                news += self._read_one(path, heard, view)
            elif path in self._ending:
                self._ended(path, heard)
            elif heard.far and heard.runs:
                by_user = await asyncio.to_thread(_user_stopped, path)
                news.append(self._stopped(path, heard, by_user=by_user))
        return news

    async def _view_of(self, path: str) -> SessionView | None:
        """The running session of a file with its last answers; None for none."""
        quote = self._listener.settings.quote_chars
        found = await sessions(
            self._service, only=[path], exchanges=1, limit=quote, sure=True
        )
        return found[0] if found else None

    async def _view_if_back(self, path: str) -> SessionView | None:
        """What :meth:`_view_of` tells once no machine is to bring the session back.

        Raises ``ConflictError`` as long as one is, or nobody can tell.
        """
        if link.reaches_others(self._engine):
            if await link.is_coming(self._engine, path):
                raise ConflictError("the session is on its way back")
        return await self._view_of(path)

    async def _ungate_elsewhere(self, path: str) -> None:
        """Have nothing wait for an approval in a session of its own on a worker."""
        try:
            view = await self._view_of(path)
            if view and view.started_by.get("id") == self._listener.id:
                mark = view.started_by
                await link.ask(self._engine, "ungate", path=path, mark=mark)
        except Exception as exc:  # noqa: BLE001 - it then asks, as for its user
            logger.warning("Approval gate not looked at", path=path, error=str(exc))

    def read_now(self, view: SessionView) -> list[dict[str, Any]]:
        """The news of one session it hears from, without waiting for its pause."""
        heard = self._heard.get(view.path)
        return self._read_one(view.path, heard, view) if heard is not None else []

    def _read_one(
        self, path: str, heard: _Heard, view: SessionView
    ) -> list[dict[str, Any]]:
        if view.path != path:
            path = self._move(path, view.path)
            heard = self._heard.get(path, heard)
        found = read_session(view, heard.baseline, self._listener.settings.quote_chars)
        self._questions.note(view, self._now())
        self._seen(path, heard, view)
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

    def _move(self, path: str, place: str) -> str:
        """Follow a session under the file that it goes on in; that file."""
        follows, heard = self._listener.state.follows, self._heard[path]
        how = follows.get(path)
        self.unfollow(path)
        if how is not None and place != lasting_path(self._listener.state.session_path):
            if place not in follows or how == ALWAYS:
                follows[place] = how
            self._heard.setdefault(place, heard)
        return place

    def _stopped(
        self, path: str, heard: _Heard, *, by_user: bool = True
    ) -> dict[str, Any]:
        """The news that a session does not run any more, for the user stopped it or not."""
        heard.runs, heard.due = False, None
        if self._listener.state.follows.get(path) == ONCE:
            self.unfollow(path)
        return {
            "kind": "stopped" if by_user else "gone",
            "wake": not by_user,
            "text": "",
            "session": normalize_session_stem(Path(path)),
            "title": heard.title,
            "at": self._now(),
            "path": path,
        }

    def _ended(self, path: str, heard: _Heard) -> None:
        """Its manager stopped that session and need not be told."""
        self._ending.discard(path)
        heard.runs, heard.due = False, None

    def _look_at_graphs(self) -> list[dict[str, Any]]:
        """Follow creatures through merges and splits; tell which sessions stopped."""
        stopped = []
        for path, heard in list(self._heard.items()):
            view = next(iter(running_here(self._engine, [path]).values()), None)
            if view is not None:
                heard.runs, heard.title = True, view.title
            moved = self._follow_moved(path, heard)
            if view is not None or not heard.runs:
                continue
            if moved:
                heard.runs, heard.due = False, None
                self.unfollow(path)
            elif path in self._ending:
                self._ended(path, heard)
            elif link.reaches_others(self._engine):
                # It may go on elsewhere; the host is asked when the pause is over.
                heard.far = True
                self._touch(path)
            else:
                stopped.append(self._stopped(path, heard))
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

    def _is_own_start(self, session_id: str) -> bool:
        store = self._engine._session_stores.get(session_id)
        return store is not None and started_by(store).get("id") == self._listener.id


def _user_stopped(path: str) -> bool:
    """Whether the user stopped a session elsewhere, by the copy here (blocking)."""
    try:
        meta = read_session_meta(current_file(path), keys=(LIFECYCLE_KEY,))
    except Exception as exc:  # noqa: BLE001 - the copy may be gone with its session
        logger.info("why a session ended is not known", path=path, error=str(exc))
        return True
    return stop_reason(read_lifecycle(meta)) == STOP_USER


__all__ = ["ALWAYS", "ONCE", "Watcher"]
