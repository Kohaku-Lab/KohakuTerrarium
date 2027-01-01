"""Persist worker sessions locally and mirror their events to the controller.

A standalone worker has no Studio lifecycle layer, so this module attaches a
shared store and event tee per graph. The tee lives as long as the graph, and
then until the controller has everything; stores remain available for resume.
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Collection, Mapping
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.delivery.shelf import MessageShelf
from kohakuterrarium.laboratory.protocols import LabNode
from kohakuterrarium.machines.answers._worker_channels import fill_channels
from kohakuterrarium.machines.answers._worker_copies import settle_copy
from kohakuterrarium.machines.answers._worker_runs import fill_runs, send_left_runs
from kohakuterrarium.session.machines.parts import (
    PART_KEY,
    is_part,
    is_runs_part,
    runs_part,
)
from kohakuterrarium.session.path_list import PathList
from kohakuterrarium.session.readonly.ends import has_more_than
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import finish_owned, open_owned_store
from kohakuterrarium.session.sync.ask import (
    announce_copy,
    mirror_ends,
    part_sent,
    wanted_part,
    withdraw_session,
)
from kohakuterrarium.session.sync.complete import complete_mirror
from kohakuterrarium.session.sync.send import SessionEventTee
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.session.autosession import (
    MintedSession,
    sweep_session_dir,
)
from kohakuterrarium.terrarium.session.observers import observe_session_stores
from kohakuterrarium.terrarium.session.successor import awaits_successor
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.look import file_key
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _default_worker_session_dir() -> Path:
    """Resolve the worker session directory using the current configuration."""
    return config_dir() / "sessions"


# Retained for display compatibility; live paths honor current configuration.
DEFAULT_WORKER_SESSION_DIR = Path.home() / ".kohakuterrarium" / "sessions"

# How long a worker that shuts down waits for its last events to be sent.
_LAST_EVENTS_SECONDS = 3.0
# The first pause and the longest before an end that the controller did not take is sent
# once more.
_AGAIN_SECONDS = (1.0, 60.0)


class _NotWholeError(Exception):
    """The controller has the records of a session, and not all that goes with them."""


@dataclass
class _Ending:
    """A session that no longer runs and is still being sent.

    ``records`` is set once the controller has its records, or cannot get them.
    ``pump`` is what still sends the events of its last run. ``of`` is the session when
    this is a part of one, once that is known. ``before`` is an earlier end of the same
    session that this one waits for.
    """

    records: asyncio.Event = field(default_factory=asyncio.Event)
    task: asyncio.Task | None = None
    pump: asyncio.Task | None = None
    of: str = ""
    before: "_Ending | None" = None

    def work(self) -> list[asyncio.Task]:
        """What still sends it, here and in the ends before it."""
        earlier = self.before.work() if self.before is not None else []
        return [*filter(None, (self.task, self.pump)), *earlier]


class WorkerSessionAttacher:
    """Tracks SessionStore + Tee pairs for one worker engine.

    ``worker_name`` lets the worker list the sessions whose mirror may lack
    something, so :meth:`catch_up` can complete them after a restart.
    """

    def __init__(
        self,
        engine: Terrarium,
        lab_node: LabNode,
        *,
        session_dir: str | Path | None = None,
        worker_name: str = "",
    ) -> None:
        self._engine = engine
        self._node = lab_node
        self._session_dir = Path(session_dir or _default_worker_session_dir())
        self._session_dir.mkdir(parents=True, exist_ok=True)
        self._graph_tees: dict[str, SessionEventTee] = {}
        self._ending: dict[str, _Ending] = {}
        # Per session whose end was not taken, the next pause, and what waits for it.
        self._pauses: dict[str, float] = {}
        self._again: dict[str, asyncio.TimerHandle] = {}
        self._deleting: set[str] = set()
        # The session whose older runs are being sent, with the work.
        self._filling: tuple[str, asyncio.Task] | None = None
        # By file, the sessions that ran before a restart.
        self._ran_before: dict[str, str] = {}
        # Those that did not run here since a restart, however many ago, and their files.
        self._left = PathList(
            self._session_dir / f".kt-left-{quote(worker_name, safe='')}.json"
            if worker_name
            else None
        )
        self._catching_up: asyncio.Task | None = None
        self._listed = PathList(
            self._session_dir / f"mirrored-{quote(worker_name, safe='')}.json"
            if worker_name
            else None
        )
        # Exists once older copies were given their channel messages.
        self._channels_filled = (
            self._session_dir / f".kt-channels-{quote(worker_name, safe='')}"
        )
        # Exists once older copies were given their sub-agent runs.
        self._runs_filled = (
            self._session_dir / f".kt-runs-{quote(worker_name, safe='')}"
        )
        # Where a split puts new files when the engine has no session dir.
        engine._split_dir = self._session_dir
        # The messages of creatures here that wait for another machine.
        self.shelf = MessageShelf(
            self._session_dir / f".kt-waiting-{quote(worker_name, safe='')}.db"
        )
        engine._ended_session = self._listed.get
        engine._records_sent = self.records_sent
        engine._send_added = self.send_added
        engine._deleting_ended = self.deleting
        # adopt_session bypasses the per-creature attach hook, so observe direct
        # store registration to install a tee for resumed graphs.
        self._wrap_engine_session_stores()
        # Events on their way when the connection ends are lost with it.
        if (on_disconnect := getattr(lab_node, "on_node_disconnect", None)) is not None:
            on_disconnect(self._recheck_mirrors)

    def _recheck_mirrors(self, _node_id: str) -> None:
        for tee in self._graph_tees.values():
            tee.recheck()

    def _wrap_engine_session_stores(self) -> None:
        """Observe store registration without wrapping an existing observer twice."""
        observe_session_stores(
            self._engine,
            self._on_store_registered,
            saved=self._on_graph_saved,
            gone=self._on_store_gone,
        )

    def _on_graph_saved(self, graph_id: str, store: SessionStore) -> None:
        """Pass on what a checkpoint changed in the session's metadata."""
        tee = self._graph_tees.get(graph_id)
        if tee is not None and tee._store is store:
            if graph_id in self._engine._topology.graphs:
                tee.send_meta()
            else:
                self._end(graph_id)
        self._end_replaced()

    def _on_store_gone(self, graph_id: str, store: SessionStore) -> None:
        """End the graph's tee once the change that took its store is complete."""
        tee = self._graph_tees.get(graph_id)
        if tee is not None and tee._store is store:
            tee._loop.call_soon(self._end_replaced)

    def _end_replaced(self) -> None:
        """End the tees of graphs without a store, once a successor is ready."""
        for graph_id, tee in list(self._graph_tees.items()):
            if graph_id in self._engine._session_stores:
                continue
            if not awaits_successor(self._engine, tee._store):
                self._end(graph_id)
            elif not tee._store._closed:
                tee.send_meta()

    def end_graph(self, graph_id: str) -> None:
        """End the mirroring of an unloaded graph, before its store closes."""
        if graph_id in self._graph_tees:
            self._end(graph_id)

    def _end(self, graph_id: str) -> None:
        """Send the rest of a session that no longer runs, then forget it."""
        tee = self._graph_tees.pop(graph_id)
        if not tee._store._closed:
            run_state.set_lifecycle(
                tee._store, live=False, stop_reason=run_state.STOP_USER
            )
        pump = tee.finish()

        async def finish() -> None:
            await pump
            if await self._part_taken(graph_id):
                return
            if not tee.rest_sent:
                raise _NotWholeError(graph_id)
            await self._confirm(graph_id)

        ending = self._keep_until_done(graph_id, finish, tee.records_sent)
        ending.pump = pump
        ending.task.add_done_callback(lambda _: pump.cancel())

    async def _part_taken(self, session_id: str) -> bool:
        """Whether another machine has the session now; then its part is on its way.

        What this one recorded alone goes to the controller, which makes a branch of it.
        """
        path = self._listed.get(session_id)
        if path is None or is_part(session_id):
            return False
        part = await wanted_part(self._node, session_id)
        if part is None:
            return False
        known = part.get("known")
        if known is None or await finish_owned(
            asyncio.to_thread(has_more_than, path, known)
        ):
            await self.send_copy(
                path, part["id"], {"session_id": part["id"], PART_KEY: part}
            )
        runs_id = runs_part(part["id"])
        self._listed.add(runs_id, path)
        behind = self._ending.get(part["id"])
        self._complete_runs(runs_id, path, behind=behind, of=session_id)
        self._listed.remove(session_id)
        return True

    async def _confirm(self, graph_id: str) -> None:
        """Take a session off the list once the controller has all of it."""
        if graph_id in self._listed and graph_id not in self._graph_tees:
            await self._settled(graph_id)

    async def _settled(self, session_id: str) -> None:
        """Forget a session that ended and is with the controller, whole."""
        path = self._listed.get(session_id)
        taken = await mirror_ends(self._node, session_id) is not None
        if session_id in self._graph_tees:
            return
        self._listed.remove(session_id)
        if taken and path is not None:
            await finish_owned(asyncio.to_thread(settle_copy, path, session_id))

    def _keep_until_done(
        self,
        graph_id: str,
        work: Callable[[], Awaitable[None]],
        records: asyncio.Event,
    ) -> _Ending:
        """Run ``work`` as the end of ``graph_id``; one that fails is done again later.

        What goes with the records is left for the next start after some tries.
        """
        ending = _Ending(records)

        async def run() -> None:
            try:
                await work()
                self._pauses.pop(graph_id, None)
            except Exception as exc:
                last = self._pauses.get(graph_id) == _AGAIN_SECONDS[1]
                if last and isinstance(exc, _NotWholeError):
                    del self._pauses[graph_id]
                    return
                if graph_id not in self._pauses:
                    logger.warning(
                        "auto-session-attach: the end of %r is sent later",
                        graph_id,
                        exc_info=True,
                    )
                self._plan_again(graph_id)
            finally:
                records.set()
                if self._ending.get(graph_id) is ending:
                    del self._ending[graph_id]

        self._ending[graph_id] = ending
        ending.task = asyncio.get_running_loop().create_task(run())
        return ending

    def _plan_again(self, session_id: str) -> None:
        """Send the end of a session once more, each time after a longer pause."""
        soon, longest = _AGAIN_SECONDS
        pause = self._pauses.get(session_id, soon)
        self._pauses[session_id] = min(2 * pause, longest)
        if (waiting := self._again.pop(session_id, None)) is not None:
            waiting.cancel()
        loop = asyncio.get_running_loop()
        self._again[session_id] = loop.call_later(pause, self._end_again, session_id)

    def _end_again(self, session_id: str) -> None:
        self._again.pop(session_id, None)
        path = self._listed.get(session_id)
        runs = session_id in self._graph_tees or session_id in self._ending
        if path is None or not Path(path).exists():
            self._pauses.pop(session_id, None)
        elif not runs and session_id not in self._deleting:
            self._complete(session_id, Path(path))

    async def records_sent(self, session_id: str) -> None:
        """Return once the controller has every record of a session that ended here.

        One that runs, is being deleted, or that nobody here knows, is not waited for.
        """
        if session_id in self._graph_tees or session_id in self._deleting:
            return
        ending = self._ending.get(session_id)
        if ending is None and (path := self._listed.get(session_id)) is not None:
            ending = self._complete(session_id, path)
        if ending is not None:
            await ending.records.wait()

    def send_added(self, session_id: str, path: Path) -> None:
        """Send the controller what was added to the file of a session that ended here."""
        self._listed.add(session_id, path)
        self._complete(session_id, path)

    def _complete(self, session_id: str, path: Path) -> _Ending:
        """Bring the mirror of a session up to date from its file.

        What is still on its way is sent before.
        """
        if is_runs_part(session_id):
            return self._complete_runs(session_id, path)
        records = asyncio.Event()
        before = self._ending.get(session_id)

        async def complete() -> None:
            if before is not None:
                if before.records.is_set():
                    # What it still sends is compared again here, behind the records.
                    before.task.cancel()
                await asyncio.wait([before.task])
                ending.before = None
                if session_id in self._graph_tees:
                    return
                self._listed.add(session_id, path)
            if await self._part_taken(session_id):
                return
            whole = await complete_mirror(
                self._node,
                session_id,
                path,
                session_at=self._session_at,
                records_sent=records,
            )
            if not whole:
                raise _NotWholeError(session_id)
            if is_part(session_id):
                await part_sent(self._node, session_id)
                self._listed.remove(session_id)
            elif session_id not in self._graph_tees:
                await self._settled(session_id)

        ending = self._keep_until_done(session_id, complete, records)
        ending.before = before
        return ending

    def _complete_runs(
        self, part_id: str, path: Path, *, behind: _Ending | None = None, of: str = ""
    ) -> _Ending:
        """Send the sub-agent runs of a session that another machine has now.

        They go ``behind`` what this one recorded of it alone.
        """

        async def complete() -> None:
            await self._know_whole(ending, path)
            if behind is not None:
                await asyncio.wait([behind.task])
            if not await send_left_runs(self._node, part_id, ending.of, path):
                raise _NotWholeError(part_id)
            await part_sent(self._node, part_id)
            self._listed.remove(part_id)

        records = asyncio.Event()
        records.set()
        ending = self._keep_until_done(part_id, complete, records)
        ending.of = of
        return ending

    async def _know_whole(self, ending: _Ending, path: Path) -> None:
        """Read from its file which session an ending part belongs to."""
        if not ending.of:
            meta = await finish_owned(asyncio.to_thread(read_session_meta, path))
            ending.of = str(meta.get("session_id") or "")

    def _session_at(self, path: str) -> str | None:
        """The session whose file is ``path``."""
        known = [
            *((sid, item.path) for sid, item in self._engine._session_stores.items()),
            *self._listed.items(),
        ]
        wanted = file_key(path)
        found = next((sid for sid, at in known if file_key(at) == wanted), None)
        return found or self._ran_before.get(wanted)

    def _new_tee(self, graph_id: str, store: SessionStore, **held) -> None:
        """Record that the graph's session runs here, and mirror its store from now on."""
        before = run_state.read_lifecycle(store)
        run_state.thaw(store)
        run_state.set_lifecycle(store, live=True)
        tee = SessionEventTee(
            graph_id, store, self._node, session_at=self._session_at, **held
        )
        tee.lifecycle_before = before
        tee.attach()
        self._graph_tees[graph_id] = tee
        self._listed.add(graph_id, store.path)
        tee.ran_in = self._left.get(graph_id)
        self._left.remove(graph_id)

    def left_in(self, session_id: str) -> Path | None:
        """The file a session ran in when its program ended; None once it ran again."""
        return self._left.get(session_id)

    async def send_copy(
        self, path: str | Path, session_id: str, changes: Mapping[str, Any]
    ) -> None:
        """Give the controller a session file as a saved session of its own.

        Returns when the copy exists there; its events follow, after a restart if
        need be.
        """
        await announce_copy(self._node, path, session_id=session_id, changes=changes)
        if await mirror_ends(self._node, session_id) is None:
            raise RuntimeError(f"the controller did not take {session_id!r}")
        self._listed.add(session_id, path)
        ending = self._complete(session_id, Path(path))
        ending.of = str((changes.get(PART_KEY) or {}).get("session_id") or "")

    def catch_up(self) -> None:
        """Start completing the mirrors of sessions that ran before a restart."""
        waiting = [
            item for item in self._listed.items() if item[0] not in self._graph_tees
        ]
        self._ran_before = {file_key(path): session_id for session_id, path in waiting}
        for session_id, path in waiting:
            self._left.add(session_id, path)

        async def complete_all() -> None:
            following = []
            for session_id, path in waiting:
                if (
                    session_id in self._graph_tees
                    or session_id in self._deleting
                    or session_id not in self._listed
                ):
                    continue
                ending = self._ending.get(session_id)
                ending = ending or self._complete(session_id, path)
                following.append(ending.task)
                await ending.records.wait()
            try:
                await fill_channels(
                    self._node,
                    self._session_dir,
                    self._channels_filled,
                    runs=self._graph_tees.__contains__,
                )
            except Exception:
                logger.warning(
                    "auto-session-attach: older copies get their channel messages "
                    "at the next start",
                    exc_info=True,
                )
            if following:
                await asyncio.wait(following)
            try:
                await fill_runs(
                    self._node,
                    self._session_dir,
                    self._runs_filled,
                    self._until_deleted,
                )
            except Exception:
                logger.warning(
                    "auto-session-attach: older copies get their sub-agent runs "
                    "at the next start",
                    exc_info=True,
                )

        self._catching_up = asyncio.get_running_loop().create_task(complete_all())

    async def _until_deleted(self, session_id: str, work: Awaitable[bool]) -> bool:
        """What ``work`` for a session returns, False once the session is deleted."""
        task = asyncio.ensure_future(work)
        self._filling = (session_id, task)
        try:
            if session_id in self._deleting:
                task.cancel()
            await asyncio.wait([task])
            return not task.cancelled() and task.result()
        finally:
            task.cancel()
            self._filling = None

    async def hand_over(self, within: float) -> bool:
        """:meth:`finish` for a worker that ends for good, which may have just started.

        What waits for another try, or was given up, is tried at once and again.
        """
        until = asyncio.get_running_loop().time() + within
        for session_id, _ in self._listed.items():
            if (waiting := self._again.pop(session_id, None)) is not None:
                waiting.cancel()
            self._pauses.pop(session_id, None)
            self._end_again(session_id)
        while asyncio.get_running_loop().time() < until:
            # One that ends may leave a part of it that is sent after it.
            sending = [one.task for one in self._ending.values()]
            caught_up = self._catching_up is not None and self._catching_up.done()
            if caught_up and not sending and not self._again:
                break
            await asyncio.sleep(0.05)
        return await self.finish(max(1.0, until - asyncio.get_running_loop().time()))

    async def finish(self, within: float = _LAST_EVENTS_SECONDS) -> bool:
        """Give what waits to be sent ``within`` seconds, then close; whether the
        controller has all of it.

        What is left is sent by :meth:`catch_up` at the next start.
        """

        tees = dict(self._graph_tees)
        for tee in tees.values():
            run_state.mark_shutdown(tee._store)

        async def arrive() -> bool:
            sending = [tee.finish() for tee in tees.values()]
            ending = [one.task for one in self._ending.values()]
            # those of an earlier run that wait for their turn too
            came = []
            if waiting := [*filter(None, [*sending, self._catching_up]), *ending]:
                came = await asyncio.gather(*waiting, return_exceptions=True)
                await mirror_ends(self._node, next(iter(tees), "none"))
            failed = any(isinstance(one, BaseException) for one in came)
            # A session that ran before stays listed until the controller has it.
            left = any(
                session_id not in tees and Path(path).exists()
                for session_id, path in self._listed.items()
            )
            return not (failed or left) and all(one.rest_sent for one in tees.values())

        try:
            return await asyncio.wait_for(arrive(), within)
        except Exception:
            logger.warning("auto-session-attach: not every event was sent in time")
            return False
        finally:
            self.close_all()

    def _held_by_mirror(
        self, graph_id: str, store: SessionStore
    ) -> dict[str, int] | None:
        """What the graph's mirror has of ``store``; None when that is all of it.

        A store that a merge or split copied from sessions mirrored here is new
        to the mirror, but for what the graph recorded before.
        """
        parents = {str(sid) for sid in store.meta.get("parent_session_ids") or ()}
        if not any(tee.source_id in parents for tee in self._graph_tees.values()):
            return None
        previous = self._graph_tees.get(graph_id)
        return {} if previous is None else previous.held

    def _on_store_registered(self, graph_id: str, store: SessionStore) -> None:
        """Install a tee for a newly registered graph if one is not active."""
        existing = self._graph_tees.get(graph_id)
        if existing is not None and existing._store is store:
            return
        try:
            held = self._held_by_mirror(graph_id, store)
            self.discard_graph(graph_id)
            self._new_tee(graph_id, store, held=held)
        except RuntimeError:
            # Registration may precede the event loop; a later creature attach
            # retries installation without failing session adoption.
            pass
        except Exception:  # pragma: no cover - defensive
            logger.exception(
                "auto-session-attach: failed to install Tee for resumed graph %r",
                graph_id,
            )

    async def attach(self, creature_id: str) -> None:
        """Attach a creature to its graph's shared store and event tee.

        A new store opens on a thread. Raises ``KeyError`` when the creature
        is removed meanwhile.
        """
        try:
            creature = self._engine.get_creature(creature_id)
        except KeyError:
            logger.debug(
                "auto-session-attach: creature %r not found on engine; skip",
                creature_id,
            )
            return

        minted: MintedSession | None = None
        opened_for = ""
        try:
            # A merge while the file opens can bring a store or another graph id.
            while (
                graph_id := creature.graph_id
            ) not in self._engine._session_stores and opened_for != graph_id:
                if minted is not None:
                    stale, minted = minted, None
                    await stale.discard()
                opened_for = graph_id
                minted = await self._open_store(graph_id, creature)
            if self._engine._creatures.get(creature_id) is not creature:
                raise KeyError(f"creature {creature_id!r} was removed")
            store = self._engine._session_stores.get(graph_id)
            if store is None:
                if minted.created:
                    creature.created_session = str(minted.store.path)
                store, minted = minted.store, None
                # Publication installs the tee, which snapshots the metadata.
                self._engine._session_stores[graph_id] = store
                self._engine._owned_sessions.add(graph_id)
            else:
                self._ensure_store_meta(store, graph_id, creature)
            self._bind(creature, graph_id, store)
        finally:
            if minted is not None:
                await minted.discard()

    async def _open_store(self, graph_id: str, creature) -> MintedSession:
        """Open the graph's store with its metadata written, on a thread."""
        path = self._session_dir / f"{graph_id}.kohakutr"
        created = not path.exists()

        def opener() -> SessionStore:
            sweep_session_dir(self._engine)
            store = SessionStore(str(path), writer_lock=True)
            try:
                self._ensure_store_meta(store, graph_id, creature)
            except BaseException:
                store.close(update_status=False)
                raise
            return store

        return MintedSession(await open_owned_store(opener), created, None)

    def _bind(self, creature, graph_id: str, store: SessionStore) -> None:
        """Point the creature at ``store`` and see that the graph has a tee."""
        creature_id = creature.creature_id
        try:
            creature.agent.attach_session_store(store)
        except Exception:  # pragma: no cover - defensive
            logger.exception(
                "auto-session-attach: agent.attach_session_store failed for %r",
                creature_id,
            )
            return

        if graph_id not in self._graph_tees:
            self._new_tee(graph_id, store)

    def _ensure_store_meta(self, store: SessionStore, graph_id: str, creature) -> None:
        """Initialize resumable metadata or add the creature to its agent list."""
        agent = getattr(creature, "agent", None)
        cfg = getattr(agent, "config", None)
        name = getattr(cfg, "name", None) or creature.creature_id
        try:
            meta = store.load_meta()
        except Exception:  # pragma: no cover - defensive
            meta = {}
        if meta.get("config_type"):
            agents = list(meta.get("agents") or [])
            if name not in agents:
                agents.append(name)
                store.meta["agents"] = agents
            return
        config_path = str(getattr(cfg, "agent_path", "") or "")
        pwd = str(getattr(getattr(agent, "executor", None), "_working_dir", "") or "")
        # A portable snapshot lets any worker resume inline configurations or
        # configurations whose original directory is unavailable there.
        snapshot: dict = {}
        if isinstance(cfg, AgentConfig):
            try:
                snapshot = pack_agent_config(cfg)
            except Exception:  # pragma: no cover - defensive
                logger.exception(
                    "auto-session-attach: pack_agent_config failed for graph %r",
                    graph_id,
                )
                snapshot = {}
        try:
            store.init_meta(
                session_id=graph_id,
                config_type="agent",
                config_path=config_path,
                pwd=pwd,
                agents=[name],
                config_snapshot=snapshot,
            )
        except Exception:  # pragma: no cover - defensive
            logger.exception(
                "auto-session-attach: init_meta failed for graph %r", graph_id
            )

    def discard_graph(self, graph_id: str) -> None:
        """Stop mirroring a graph at once, whatever is still unsent."""
        if (tee := self._graph_tees.pop(graph_id, None)) is not None:
            tee.detach()
        if (ending := self._ending.pop(graph_id, None)) is not None:
            ending.task.cancel()
        self._listed.remove(graph_id)

    async def undo_graph(self, graph_id: str) -> None:
        """Stop mirroring a graph whose resume is undone.

        The controller's copy says again why the session does not run.
        """
        tee = self._graph_tees.get(graph_id)
        self.discard_graph(graph_id)
        if tee is None:
            return
        if tee.ran_in is not None:
            self._left.add(graph_id, tee.ran_in)
        try:
            await tee.undo()
        except Exception:
            logger.warning(
                "auto-session-attach: the undone resume of %r is not in its saved copy",
                graph_id,
                exc_info=True,
            )

    @asynccontextmanager
    async def deleting(self, session_id: str) -> AsyncIterator[None]:
        """Neither read nor send an ended session while its files are deleted.

        It is forgotten afterwards, unless the deletion failed.
        """
        self._deleting.add(session_id)
        try:
            work = []
            for one, at in list(self._ending.items()):
                if is_part(one) and (path := self._listed.get(one)) is not None:
                    with suppress(Exception):
                        await self._know_whole(at, path)
            parts = [one for one, at in self._ending.items() if at.of == session_id]
            for one in (session_id, *parts):
                if (ending := self._ending.pop(one, None)) is not None:
                    ending.records.set()
                    work += ending.work()
            if self._filling is not None and self._filling[0] == session_id:
                work.append(self._filling[1])
            for task in work:
                task.cancel()
            if work:
                await asyncio.wait(work)
            yield
            for one in (session_id, *parts):
                self._listed.remove(one)
        finally:
            self._deleting.discard(session_id)

    async def withdraw(self, graph_id: str, names: Collection[str]) -> None:
        """Have the mirror of a deleted session deleted; only ``names`` recorded in it."""
        self.discard_graph(graph_id)
        await withdraw_session(self._node, graph_id, names)

    def close_all(self) -> None:
        """Stop all mirroring at once."""
        if self._catching_up is not None:
            self._catching_up.cancel()
        for ending in list(self._ending.values()):
            ending.task.cancel()
        for waiting in self._again.values():
            waiting.cancel()
        self._again.clear()
        for tee in self._graph_tees.values():
            tee.detach()
        self._ending.clear()
        self._graph_tees.clear()


__all__ = ["DEFAULT_WORKER_SESSION_DIR", "WorkerSessionAttacher"]
