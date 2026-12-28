"""Selective, read-only session queries through independent read-only handles.

The file is opened read-only at the first use of a table (``open_read_file``),
so a view never writes, never creates sidecars on a checkpointed file, and
never shares a live store's connections. A live store in this process has its
buffered events flushed first so the view observes them. Occupancy is
enrolled before any handle opens.
"""

from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from kohakuterrarium.session.errors import SessionNotReadyError, SessionViewClosedError
from kohakuterrarium.session.moved import followed_meta
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.occupancy.gate import ResourceLease, acquire_legacy
from kohakuterrarium.session.search.tables.stored_vectors import STATE_TABLE
from kohakuterrarium.session.search.tables.stored_vectors import TABLE as VECTORS
from kohakuterrarium.session.store.events.discovery import (
    ATTACHED,
    discover_agents as find_agents,
    discover_attached_agents,
    discover_namespaces,
)
from kohakuterrarium.session.store.events.path_codec import coded_events
from kohakuterrarium.session.store.events.seq_index import event_seq, rows_from
from kohakuterrarium.session.store.inherited.begun import (
    BUDS_KEY,
    InheritedEvents,
    beginnings_in,
)
from kohakuterrarium.session.store.joined.chains import live_creatures
from kohakuterrarium.session.store.joined.names import (
    JOINED_KEY,
    MANIFEST_KEY,
    JoinedNames,
    has_messages,
    resolve_joined,
)
from kohakuterrarium.session.store.records.secret_rows import SettingsTable
from kohakuterrarium.session.store.records.conversation.storage import ConversationTable
from kohakuterrarium.session.vault.handles import dispose
from kohakuterrarium.session.vault.io import key_text, read_values, scan_keys
from kohakuterrarium.session.vault.lenient import LenientTable
from kohakuterrarium.session.vault.library import KVault, Vault
from kohakuterrarium.session.vault.read import (
    AbsentTable,
    OpenedOnUse,
    open_read_file,
    read_table,
)
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_TABLES = frozenset(
    {
        "meta",
        "events",
        "state",
        "conversation",
        "messages",
        "channels",
        "subagents",
        VECTORS,
        STATE_TABLE,
    }
)
_LENIENT = frozenset({"meta", "state", "messages"})
_SETTINGS = frozenset({"meta", "state"})
_PATHS = "event_paths"


def _never() -> bool:
    return False


_MISSING = object()


class SessionReadView:
    """One selectively decoded view of an existing session."""

    def __init__(self, path: str | Path) -> None:
        self._source = coerce_fs_path(path).expanduser().resolve(strict=True)
        self._file: Vault | None = None
        self._handles: dict[str, KVault | None] = {}
        self._joined: JoinedNames | None = None
        self._closed = False
        self._resource_lease: ResourceLease | None = acquire_legacy(
            self._source, "read_view"
        )
        try:
            live = live_store_for(self._source)
            if live is not None:
                if not live.is_ready:
                    raise SessionNotReadyError(
                        f"Session is still opening: {self._source}"
                    )
                live.flush_or_hold()
        except BaseException as primary:
            try:
                self.close()
            except BaseException as cleanup:
                raise primary from cleanup
            raise

    def _check_open(self) -> None:
        if self._closed:
            raise SessionViewClosedError(f"Session view is closed: {self._source}")

    def _table(self, table: str) -> KVault | None:
        if table not in _TABLES:
            raise ValueError(f"unsupported session table: {table}")
        self._check_open()
        if table not in self._handles:
            try:
                opened = self._opened(table)
            except Exception as exc:
                if self._source.exists():
                    raise
                raise FileNotFoundError(f"Session is gone: {self._source}") from exc
            self._handles[table] = opened
            if table in _LENIENT and self._handles[table] is not None:
                kind = SettingsTable if table in _SETTINGS else LenientTable
                self._handles[table] = kind(self._handles[table])
            if table == "events" and self._handles[table] is not None:
                self._handles[table] = self._with_paths(self._handles[table])
                joined = self._joined_names()
                if joined:
                    self._handles[table] = joined.events(self._handles[table])
                if begun := beginnings_in(self.get("meta", BUDS_KEY)):
                    self._handles[table] = InheritedEvents(self._handles[table], begun)
            if table == "conversation":
                whole = self._handles[table]
                self._handles[table] = ConversationTable(
                    AbsentTable(table) if whole is None else LenientTable(whole),
                    *map(self._or_absent, ("messages", "meta")),
                )
        return self._handles[table]

    def _opened(self, table: str) -> KVault | None:
        if self._file is None:
            self._file = open_read_file(self._source, snapshot=True)
        return read_table(self._file, table)

    def _or_absent(self, table: str) -> Any:
        found = self._table(table)
        return AbsentTable(table) if found is None else found

    def _joined_names(self) -> JoinedNames:
        """The creatures of this file whose history lies under several names."""
        if self._joined is None:
            self._joined = JoinedNames({})
            self._joined = self._find_joined()
        return self._joined

    def _find_joined(self) -> JoinedNames:
        events = self._table("events")
        live = live_creatures(self.get("meta", MANIFEST_KEY))
        if events is None or not live:
            return JoinedNames({})
        saved = self._table("conversation")
        known = {*(self.get("meta", "agents") or [])}
        known.update(map(key_text, scan_keys(saved)))
        # Event keys are listed only when the file names a creature it no longer has.
        if self.get("meta", JOINED_KEY) is None and not known - set(live):
            return JoinedNames({})
        return resolve_joined(
            lambda key: self.get("meta", key),
            events,
            {key.rsplit(":e", 1)[0] for key in self._event_keys() if ":e" in key},
            lambda name: has_messages(self.get("conversation", name)),
        )

    def _with_paths(self, events: KVault) -> Any:
        """``events`` decoding branch paths through the file's node table."""
        return coded_events(events, OpenedOnUse(self._open_paths), encodes=_never)

    def _open_paths(self) -> Any:
        self._check_open()
        paths = self._opened(_PATHS)
        return AbsentTable(_PATHS) if paths is None else paths

    def get(self, table: str, key: str, default: Any = None) -> Any:
        vault = self._table(table)
        if vault is None:
            return default
        try:
            value = vault.get(key, _MISSING)
        except Exception as exc:
            logger.warning(
                "Unreadable session value", table=table, key=key, error=str(exc)
            )
            return default
        return default if value is _MISSING else value

    def has_rows(self, table: str) -> bool:
        """Whether ``table`` holds anything; reads no value."""
        found = self._table(table)
        return found is not None and next(iter(found.keys()), None) is not None

    def events_from(self, agent: str, start: int) -> Iterator[tuple[int, Any]]:
        """``(seq, event)`` of ``agent`` from ``start`` on, in order."""
        for key, event in self.event_rows(agent, start):
            yield event_seq(key, agent), event

    def event_rows(self, agent: str, start: int) -> Iterator[tuple[str, Any]]:
        """``(key, event)`` of ``agent`` from the sequence number ``start`` on, in order."""
        events = self._table("events")
        keys = [] if events is None else rows_from(events, agent, start)
        yield from self._values("events", [key for _, key in keys])

    def attached_to(self, agents: Iterable[str]) -> list[dict[str, Any]]:
        """The agents attached to these, as ``discover_attached_agents`` tells them."""
        events = self._table("events")
        if events is None:
            return []
        keys = (
            key_text(key)
            for agent in agents
            for key in scan_keys(events, f"{agent}{ATTACHED}")
        )
        return discover_attached_agents(discover_namespaces(keys))

    def items(
        self,
        table: str,
        *,
        prefix: str = "",
        wanted: Callable[[str], bool] | None = None,
    ) -> Iterator[tuple[str, Any]]:
        """Yield decoded rows in key order, skipping unreadable ones.

        With ``wanted`` only the rows whose key it says yes to are decoded. A generator
        outliving ``close`` stops instead of reading further.
        """
        vault = self._table(table)
        if vault is None:
            return
        keys = scan_keys(vault, prefix or None)
        if wanted is not None:
            keys = [key for key in keys if wanted(key_text(key))]
        yield from self._values(table, keys)

    def _values(self, table: str, keys: list[Any]) -> Iterator[tuple[str, Any]]:
        """The decoded rows of ``keys``, those there are and can be read."""
        vault = self._table(table)

        def unreadable(key: Any, exc: Exception) -> None:
            logger.warning(
                "Unreadable session value",
                table=table,
                key=key_text(key),
                error=str(exc),
            )

        rows = read_values(vault, keys, on_unreadable=unreadable)
        while not self._closed:
            try:
                key, value = next(rows)
            except StopIteration:
                return
            except Exception:
                if self._closed:
                    return
                raise
            if self._closed:
                return
            yield key_text(key), value

    def channel_names(self) -> list[str]:
        """The channels something was said in."""
        vault = self._table("channels")
        keys = scan_keys(vault, None) if vault is not None else ()
        return sorted({key_text(key).rpartition(":m")[0] for key in keys})

    def load_meta(self, *, discover_agents: bool = True) -> dict[str, Any]:
        meta = dict(self.items("meta"))
        known = list(meta.get("agents") or [])
        if discover_agents:
            found = find_agents(self._namespaces())
            known += [name for name in found if name not in known]
        meta["agents"] = known
        return followed_meta(self._joined_names().meta(meta))

    def _namespaces(self) -> list[str]:
        """Every event namespace; a store writing the file here knows them already."""
        self._check_open()
        live = live_store_for(self._source)
        if live is not None and live.is_ready:
            try:
                written = live.written_namespaces()
            except Exception as exc:
                logger.debug("The live store is closing", error=str(exc))
            else:
                if written is not None:
                    return written
        return discover_namespaces(self._event_keys())

    def _event_keys(self) -> Iterator[str]:
        """Event keys in order; namespace discovery reads keys, never payloads."""
        vault = self._table("events")
        if vault is None:
            return
        keys = vault.keys()
        while not self._closed:
            try:
                key = next(keys)
            except StopIteration:
                return
            except Exception:
                if self._closed:
                    return
                raise
            if self._closed:
                return
            yield key_text(key)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._handles.clear()
        released = False
        try:
            released = self._file is None or dispose(self._file)
        finally:
            lease, self._resource_lease = self._resource_lease, None
            if lease is not None:
                lease.finish(source_released=released)

    def __enter__(self) -> "SessionReadView":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            self.close()
        except BaseException as cleanup:
            if exc is not None:
                raise exc.with_traceback(tb) from cleanup
            raise
