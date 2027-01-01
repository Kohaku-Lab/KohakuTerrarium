"""Read a creature that cannot answer from the file this computer has of its session.

Its machine is away, or the node process of this computer is held up.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.session.conversation.chosen import (
    encode_branch_view,
    load_persisted_branch_view,
)
from kohakuterrarium.errors import (
    ArtifactDeletedError,
    NotFoundError,
    WorkspaceFileError,
)
from kohakuterrarium.session.history.records import history_detail, history_page
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.session.pearls.read import (
    find_version,
    pearl_lists,
    read_content,
    read_version,
)
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.core.memory.saved import saved_memory
from kohakuterrarium.session.run_state import ACTIVE, STARTED, read_run
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.digest import job_of
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.studio.node.sessions.here import directory_of
from kohakuterrarium.terrarium.multi_node.away.absent import missed_creature
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.studio.persistence.viewer.calls import build_call_payload
from kohakuterrarium.studio.persistence.viewer.subagents import (
    build_subagent_conversation_payload,
)
from kohakuterrarium.terrarium.multi_node.routing import (
    creature_graph_id,
    unheard_creature,
)

_CALLS = ("tool_call", "subagent_call")
_RESULTS = ("tool_result", "subagent_result")


def _at_work(events: list[dict[str, Any]], since: float) -> list[str]:
    """The jobs that began after ``since`` and have no result."""
    now = [event for event in events if float(event.get("ts") or 0.0) >= since]
    begun = {job_of(event) for event in now if event.get("type") in _CALLS}
    over = {job_of(event) for event in now if event.get("type") in _RESULTS}
    return sorted(begun - over - {""})


@dataclass(frozen=True)
class KeptCopy:
    """The records of one creature in the file its machine writes or sends them to.

    ``runs`` is whether the process that writes the file is there and only silent.
    """

    path: Path
    node: str
    graph_id: str
    creature_id: str
    record_key: str
    runs: bool = False

    async def page(self, **kwargs: Any) -> dict[str, Any]:
        """One page of its history, as the creature itself would answer."""

        def read(store: SessionStore) -> dict[str, Any]:
            view = self._view(store)
            page = history_page(
                store,
                self.record_key,
                envelope={
                    "creature_id": self.creature_id,
                    "session_id": self.graph_id,
                    "branch_view": encode_branch_view(view),
                },
                **kwargs,
            )
            if not self.runs:
                # Whether it works is not known here.
                page["is_processing"] = None
            run = read_run(store, self.record_key) if self.runs else None
            if run is not None and kwargs.get("before") is None:
                page["from_file"] = True
                page["is_processing"] = run["state"] in (STARTED, ACTIVE)
                page["live_job_ids"] = _at_work(page["events"], run["boot_at"])
            return page

        return await self._read(read)

    async def detail(self, **kwargs: Any) -> dict[str, Any]:
        """One record in full."""
        return await self._read(
            lambda store: history_detail(store, self.record_key, **kwargs)
        )

    async def event(self, event_id: int) -> dict[str, Any]:
        """One event in full; ``KeyError`` when there is none."""
        event = await self._read(
            lambda store: store.get_event_by_id(self.record_key, event_id)
        )
        if event is None:
            raise KeyError(f"event {event_id} not found")
        return {"event": event, "creature_id": self.creature_id}

    async def call(self, job_id: str, **which: Any) -> dict[str, Any]:
        """One call with everything it was given and gave back."""
        return await self._read(
            lambda store: build_call_payload(
                store, self.graph_id, agent=self.record_key, job_id=job_id, **which
            )
        )

    async def list_pearls(self, branch_view: dict | None = None) -> dict[str, Any]:
        """Its pearls, on the branch it shows unless another one is given."""
        if branch_view:
            return await self._read(
                lambda store: pearl_lists(store, self.record_key, branch_view)
            )
        return await self._read_shown(pearl_lists)

    async def pearl_version(
        self, pearl_id: str, version_id: str
    ) -> dict[str, Any] | None:
        """What the copy records of one version of a pearl."""

        def read(store: SessionStore) -> dict[str, Any] | None:
            try:
                return find_version(store, self.record_key, pearl_id, version_id)[1]
            except NotFoundError:
                return None

        return await self._read(read)

    async def read_pearl_version(
        self, pearl_id: str, version_id: str
    ) -> dict[str, Any]:
        """One version of a pearl with its text."""
        return await self._pearl(read_version, pearl_id, version_id)

    async def read_pearl_content(
        self, pearl_id: str, version_id: str
    ) -> dict[str, Any]:
        """The bytes and media type of one version of a pearl."""
        return await self._pearl(read_content, pearl_id, version_id)

    async def _pearl(
        self, read: Callable[..., dict[str, Any]], pearl_id: str, version_id: str
    ) -> dict[str, Any]:
        try:
            return await self._read(
                lambda store: read(store, self.record_key, pearl_id, version_id)
            )
        except ArtifactDeletedError:
            raise
        except NotFoundError as exc:
            if self.node == HOST_NODE:
                raise
            raise WorkspaceFileError(
                "away", f"This version is on {self.node}, which is not connected"
            ) from exc

    async def subagent(
        self,
        *,
        job_id: str | None = None,
        name: str | None = None,
        run: int | None = None,
    ) -> dict[str, Any]:
        """The conversation of one of its sub-agent runs, the last one of a ``name``.

        Raises ``NotFoundError`` when its machine had not sent it.
        """

        def read(store: SessionStore) -> dict[str, Any]:
            number = run
            if not job_id and run is None:
                rows = store.list_subagent_runs(parent=self.record_key, name=name)
                number = max((row["run"] for row in rows), default=0)
            return build_subagent_conversation_payload(
                store,
                self.graph_id,
                parent=self.record_key,
                job_id=job_id,
                name=name,
                run=number,
            )

        return await self._read(read)

    async def memory(self) -> dict[str, Any]:
        """Its notes and those of its team."""
        return await self._read_shown(saved_memory)

    def _view(self, store: SessionStore) -> dict[int, int] | None:
        return load_persisted_branch_view(store, self.record_key)

    async def _read_shown(self, read: Callable[..., dict[str, Any]]) -> dict[str, Any]:
        """What ``read`` finds on the branch that is shown.

        Rows of a branch that is not shown are written after the view that says so.
        """

        def settled(store: SessionStore) -> dict[str, Any]:
            now = self._view(store)
            while True:
                view, found = now, read(store, self.record_key, now)
                if (now := self._view(store)) == view:
                    return found

        return await self._read(settled)

    async def _read(self, read: Callable[[SessionStore], Any]) -> Any:
        def run() -> Any:
            store = SessionStore.open_readonly(self.path)
            try:
                return read(store)
            finally:
                store.close()

        return await asyncio.to_thread(run)


async def kept_copy(service: Any, session_id: str, name: str) -> KeptCopy | None:
    """The copy for the creature called ``name``; None unless its team misses it."""
    if getattr(service, "mirror", None) is None:
        return None
    absent = unheard_creature(service, name, session_id)
    if absent is None and (missed := missed_creature(service, name, session_id)):
        (node, graph_id), creature_id = missed
        return await copy_from(service, node, graph_id, creature_id)
    if absent is None or absent.connected:
        return None
    return await copy_from(service, absent.node, absent.graph_id, absent.creature_id)


async def copy_of_connected(service: Any, creature_id: str) -> KeptCopy | None:
    """The copy for a creature that runs on a connected machine; None for one here."""
    home = getattr(service, "home_of", lambda _creature_id: None)(creature_id)
    if home in (None, HOST_NODE):
        return None
    graph_id = await creature_graph_id(service, creature_id)
    return await copy_from(service, home, graph_id, creature_id) if graph_id else None


async def copy_of_own(service: Any, creature_id: str) -> KeptCopy | None:
    """The session file, for a creature of this computer's node process."""
    directory = directory_of(service)
    known = directory and directory.creature(creature_id)
    path = known and directory.path(known.graph_id)
    meta = await asyncio.to_thread(_meta, path) if path else None
    key = meta and record_key(service, HOST_NODE, creature_id, meta)
    if not key:
        return None
    runs = directory.is_current
    return KeptCopy(path, HOST_NODE, known.graph_id, creature_id, key, runs)


async def copy_from(
    service: Any, node: str, graph_id: str, creature_id: str
) -> KeptCopy | None:
    """The copy for a creature of ``node``, whether that is there or not."""
    if (mirror := getattr(service, "mirror", None)) is None:
        return None
    mirror.checkpoint(graph_id)
    path = mirror.path_of(graph_id)
    meta = await asyncio.to_thread(_meta, path)
    key = meta and record_key(service, node, creature_id, meta)
    return KeptCopy(path, node, graph_id, creature_id, key) if key else None


async def kept_copies(service: Any, session_id: str) -> list[KeptCopy]:
    """The copy for each creature of a session, with its team, whose machine is away."""
    record = record_of(service)
    team = record.team_of(service, session_id)
    away = [one for one in record.ids_away() if record.away[one][1] in team]
    found = [await kept_copy(service, session_id, one) for one in sorted(away)]
    return [copy for copy in found if copy is not None]


def _meta(path: Path) -> dict[str, Any] | None:
    keys = (MANIFEST_KEY, "agents")
    return dict(read_session_meta(path, keys=keys)) if path.exists() else None


def record_key(
    service: Any, node: str, creature_id: str, meta: dict[str, Any]
) -> str | None:
    """The name its records have in the file, whatever it is called now."""
    for one in (meta.get(MANIFEST_KEY) or {}).get("creatures") or ():
        if creature_id in (one["creature_id"], *(one.get("former_ids") or ())):
            return one["name"]
    listed = record_of(service).creatures.get(node, ())
    known = next((one for one in listed if one.creature_id == creature_id), None)
    recorded = set(meta.get("agents") or ())
    names = (*known.former_names, known.name) if known else ()
    return next((name for name in names if name in recorded), None)


__all__ = [
    "KeptCopy",
    "copy_from",
    "copy_of_connected",
    "copy_of_own",
    "kept_copies",
    "kept_copy",
    "record_key",
]
