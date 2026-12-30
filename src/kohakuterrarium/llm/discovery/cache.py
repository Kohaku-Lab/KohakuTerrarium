"""Disk-backed, stale-while-revalidate cache in front of :func:`discover_models`.

Each backend keeps one entry keyed by a digest of what changes its catalog:
config root, backend type, base URL, key variable, a hash of the
credential or login identity, and the code that reads it: the version of
KT, and for a package its code and the versions of its libraries.
Secrets are hashed, never stored. Concurrent
misses share one fetch; failures are not cached. On a cold process the last
persisted snapshot serves at once — marked ``stale`` when older than the
TTL — while a single-flight background refresh replaces it; a refresh that
fails keeps the old data serving. A fingerprint mismatch (changed base URL,
key, login, or an update) never serves disk data: it waits for a fresh fetch.
``refresh=True`` always fetches and waits.
"""

import asyncio
import hashlib
import json
import math
import os
import tempfile
import threading
import time
from collections.abc import Awaitable, Callable
import dataclasses
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from kohakuterrarium import __version__
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.llm import model_registry
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.discovery import discovery
from kohakuterrarium.llm.grok.auth import GrokTokens
from kohakuterrarium.llm.profiles.api_keys import backend_api_key
from kohakuterrarium.llm.profiles.backend_registry import package_backend
from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.packages.in_use import code_in_use
from kohakuterrarium.utils.config_dir import config_dir, config_subdir
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.env_interp import interpolate_env_vars
from kohakuterrarium.utils.file.atomic import replace_file

httpx = deferred_module("httpx")

DISCOVERY_TTL_SECONDS = 600.0

# Disk cache: one JSON snapshot per backend under the cache dir. The file
# name is a digest of the backend name (users control names: case-only
# variants collide on case-insensitive filesystems, and CON/NUL are
# reserved), keeping the plain name inside the JSON.
_DISK_SUBDIR = "provider-catalogs"

# Background refresh tasks, referenced so the loop cannot drop them early.
_BACKGROUND_REFRESHES: set = set()


@dataclass(frozen=True)
class CatalogSnapshot:
    """One provider catalog and the epoch second it was read upstream."""

    models: tuple[discovery.DiscoveredModel, ...]
    fetched_at: float
    # True when the snapshot served is older than the TTL and a background
    # refresh is in flight or just failed; the caller may still show it.
    stale: bool = False

    @property
    def fetched_at_iso(self) -> str:
        try:
            return datetime.fromtimestamp(self.fetched_at, timezone.utc).isoformat()
        except (OverflowError, OSError, ValueError):
            # A garbage timestamp must never 500 the route that serves it.
            return ""


def _digest(*parts: str) -> str:
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()


def _codex_identity() -> str:
    tokens = CodexTokens.load()
    if tokens is None:
        return ""
    account = tokens.account
    return _digest("account", account) if account else _digest(tokens.refresh_token)


def _grok_identity() -> str:
    return _digest(*(t.fingerprint for t in GrokTokens.load_bootstrap_candidates()))


def _code_of(backend_type: str) -> str:
    """The code of the package that brings ``backend_type``; "" for KT's own."""
    try:
        descriptor = package_backend(backend_type)
    except ConfigError:
        # Two packages bring it, and no list is read from either.
        return ""
    return code_in_use(descriptor.package) if descriptor is not None else ""


def backend_fingerprint(backend: LLMBackend) -> str:
    """Digest of every input that changes ``backend``'s catalog (blocking)."""
    key = backend_api_key(backend.name, backend.api_key_env)
    match backend.backend_type:
        case "codex":
            login = _codex_identity()
        case "grok-subscription":
            login = _grok_identity()
        case _:
            login = ""
    return _digest(
        str(config_dir()),
        backend.backend_type,
        interpolate_env_vars(backend.base_url) or "",
        backend.api_key_env or "",
        _digest(key) if key else "",
        login,
        __version__,
        _code_of(backend.backend_type),
    )


def _fingerprint_of(name: str) -> str | None:
    backend = load_backends().get(name)
    return None if backend is None else backend_fingerprint(backend)


async def _fetch_upstream(name, *, transport=None, registry_refresh=False):
    return await discovery.discover_models(
        name, transport=transport, registry_refresh=registry_refresh
    )


def _model_to_row(model: discovery.DiscoveredModel) -> dict:
    """JSON-safe copy of a discovered model (tuples and frozensets adapt).

    A package backend's suggested ``preset`` may carry tuples deep inside;
    JSON only has lists, so any tuple at any depth is copied to a list. The
    rebuilt model therefore carries plain dict/list types after a restart.
    """

    def _plain(value):
        if isinstance(value, dict):
            return {k: _plain(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [_plain(v) for v in value]
        return value

    row = {"id": model.id}
    row["name"] = model.name
    row["max_context"] = model.max_context
    row["max_output"] = model.max_output
    row["input_modalities"] = list(model.input_modalities)
    row["output_modalities"] = list(model.output_modalities)
    row["reasoning_levels"] = list(model.reasoning_levels)
    row["preset"] = _plain(model.preset)
    row["registry_fields"] = sorted(model.registry_fields)
    row["default_reasoning_level"] = model.default_reasoning_level
    row["speed_tiers"] = [list(pair) for pair in model.speed_tiers]
    return row


def _model_from_row(row) -> discovery.DiscoveredModel | None:
    """Rebuild a model, ignoring rows an unknown future format wrote."""
    if not isinstance(row, dict) or not isinstance(row.get("id"), str):
        return None

    def _int(value):
        # ``bool`` is an ``int`` subclass; it must not pass as a count.
        return value if type(value) is int and value > 0 else None

    def _strs(value):
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            return ()
        return tuple(value)

    tiers = ()
    for pair in row.get("speed_tiers") or ():
        if (
            isinstance(pair, (list, tuple))
            and len(pair) == 2
            and all(isinstance(part, str) for part in pair)
        ):
            tiers += ((pair[0], pair[1]),)
    preset = row.get("preset")
    return discovery.DiscoveredModel(
        id=row["id"],
        name=row.get("name") if isinstance(row.get("name"), str) else "",
        max_context=_int(row.get("max_context")),
        max_output=_int(row.get("max_output")),
        input_modalities=_strs(row.get("input_modalities")),
        output_modalities=_strs(row.get("output_modalities")),
        reasoning_levels=_strs(row.get("reasoning_levels")),
        preset=preset if isinstance(preset, dict) else None,
        registry_fields=frozenset(_strs(row.get("registry_fields"))),
        default_reasoning_level=(
            row.get("default_reasoning_level")
            if isinstance(row.get("default_reasoning_level"), str)
            else ""
        ),
        speed_tiers=tiers,
    )


def disk_path(name: str) -> Path:
    """The persisted snapshot for ``name``, safe for any backend name.

    The stem is always a digest of the name: case-only variants (``Qwen``
    vs ``qwen``) would collide on case-insensitive filesystems, and names
    like ``CON`` or ``NUL`` are reserved on Windows. The plain name is
    stored inside the JSON, not in the path.
    """
    stem = _digest("name", name)[:32]
    return config_subdir(_DISK_SUBDIR) / f"{stem}.json"


def _read_disk_snapshot(name: str, fingerprint: str) -> CatalogSnapshot | None:
    """The persisted snapshot when its fingerprint matches; else ``None``.

    Unreadable, corrupt, or unknown-shaped files are ignored silently.
    Timestamps that are not finite positive epoch seconds count as corrupt.
    """
    try:
        path = disk_path(name)
        if not path.is_file():
            return None
        with open(path, encoding="utf-8") as stream:
            payload = json.load(stream)
        if not isinstance(payload, dict):
            return None
        stored = payload.get("fingerprint")
        fetched_at = payload.get("fetched_at")
        rows = payload.get("models")
        if (
            not isinstance(stored, str)
            or stored != fingerprint
            or type(fetched_at) not in (int, float)
            or not math.isfinite(fetched_at)
            or fetched_at <= 0
            or not isinstance(rows, list)
        ):
            return None
        models = tuple(
            model
            for model in (_model_from_row(row) for row in rows)
            if model is not None
        )
        return CatalogSnapshot(models, float(fetched_at))
    except Exception:
        return None


def _write_disk_snapshot(
    name: str, fingerprint: str, snapshot: CatalogSnapshot
) -> None:
    """Atomically persist a snapshot; any error leaves the old copy alone."""
    try:
        payload = json.dumps(
            {
                "name": name,
                "fingerprint": fingerprint,
                "fetched_at": snapshot.fetched_at,
                "models": [_model_to_row(model) for model in snapshot.models],
            }
        )
        path = disk_path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, staging = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(payload)
            replace_file(staging, path)
        finally:
            if os.path.exists(staging):
                os.unlink(staging)
    except Exception:
        pass


def _drop_disk_snapshot(name: str) -> None:
    """Remove the persisted snapshot, ignoring missing or failing deletes."""
    try:
        disk_path(name).unlink(missing_ok=True)
    except Exception:
        pass


class DiscoveryCache:
    """TTL + single-flight cache of provider catalogs, one entry per backend.

    Cold memory falls back to the disk snapshot for the same fingerprint:
    it serves at once (``stale`` past the TTL) while a single-flight
    background refresh replaces it. A refresh that fails keeps the old
    data serving.
    """

    def __init__(
        self,
        *,
        ttl: float = DISCOVERY_TTL_SECONDS,
        clock: Callable[[], float] = time.time,
        fetch: Callable[..., Awaitable[list]] = _fetch_upstream,
        fingerprint: Callable[[str], str | None] = _fingerprint_of,
        reader: Callable[[str, str], tuple[str, CatalogSnapshot] | None] | None = None,
        writer: Callable[[str, str, CatalogSnapshot], None] | None = None,
    ) -> None:
        self._ttl = ttl
        self._clock = clock
        self._fetch = fetch
        self._fingerprint = fingerprint
        # Disk hooks, injectable for tests; the defaults read and write the
        # per-backend snapshot under KT's cache dir.
        self._read_disk = reader or _read_disk_snapshot
        self._write_disk = writer or _write_disk_snapshot
        self._entries: dict[str, tuple[str, CatalogSnapshot]] = {}
        self._flights: dict[tuple[str, str], asyncio.Task] = {}
        self._generations: dict[str, int] = {}
        # Keys whose running flight must also do the manual models.dev
        # recheck, set by a user refresh that joined an automatic one.
        self._manual_recheck: set[tuple[str, str]] = set()
        self._lock = threading.Lock()

    async def get(
        self,
        name: str,
        *,
        refresh: bool = False,
        registry_refresh: bool = False,
        transport: "httpx.AsyncBaseTransport | None" = None,
    ) -> CatalogSnapshot:
        """Return ``name``'s catalog, fetching on miss, expiry or ``refresh``.

        The disk snapshot for the same fingerprint serves a cold process
        immediately, marked ``stale`` when older than the TTL, and schedules
        one background refresh; a failed refresh keeps serving the old data.
        ``refresh=True`` always waits for a fresh fetch, joining any
        in-flight one. ``registry_refresh`` only decides whether an
        accompanying models.dev recheck may run early: it is for calls the
        user initiated, never for automatic revalidation.
        """
        fingerprint = await asyncio.to_thread(self._fingerprint, name)
        if fingerprint is None:
            models = await self._fetch(
                name,
                transport=transport,
                registry_refresh=registry_refresh,
            )
            return CatalogSnapshot(tuple(models), self._clock())
        key = (name, fingerprint)
        pending: asyncio.Task | None = None
        with self._lock:
            cached = self._entries.get(name)
            if (
                not refresh
                and cached is not None
                and cached[0] == fingerprint
                and 0 <= self._clock() - cached[1].fetched_at < self._ttl
            ):
                return cached[1]
            flight = self._flights.get(key)
            in_flight = flight is not None and flight.get_loop() is (
                asyncio.get_running_loop()
            )
            if in_flight:
                if registry_refresh:
                    # A user refresh joined a flight that an automatic
                    # revalidation started without the flag. The flight's
                    # fetch arguments are frozen, so the manual models.dev
                    # recheck is kicked directly: load_index's own refresh
                    # window, backoff and single-flight still bound it.
                    self._manual_recheck.add(key)
                    self._kick_registry_recheck(transport)
                pending = flight
            elif cached is not None and cached[0] == fingerprint and not refresh:
                # Memory holds the data but it is expired: serve it as
                # stale and refresh once in the background instead of
                # blocking the caller. The flight itself is the dedupe:
                # a later expiry re-arms only after it lands.
                pending = self._spawn_refresh(name, fingerprint, transport)
                return dataclasses.replace(cached[1], stale=True)
            elif cached is None and not refresh:
                disk = self._read_disk(name, fingerprint)
                if disk is not None:
                    # Cold process: the persisted snapshot for this exact
                    # fingerprint serves at once; a stale one refreshes in
                    # the background while the caller keeps using it.
                    self._entries[name] = (fingerprint, disk)
                    if self._clock() - disk.fetched_at >= self._ttl:
                        pending = self._spawn_refresh(name, fingerprint, transport)
                    else:
                        pending = None
                    return dataclasses.replace(
                        disk, stale=self._clock() - disk.fetched_at >= self._ttl
                    )
            if pending is None:
                # No memory entry, no disk copy: fetch in the foreground.
                generation = self._generations.get(name, 0)
                pending = asyncio.ensure_future(
                    self._load(
                        name,
                        fingerprint,
                        generation,
                        transport,
                        registry_refresh=registry_refresh,
                    )
                )
                pending.add_done_callback(lambda done: self._land(key, done))
                self._flights[key] = pending
        return await asyncio.shield(pending)

    async def _load(
        self,
        name,
        fingerprint,
        generation,
        transport,
        *,
        registry_refresh=False,
    ):
        key = (name, fingerprint)
        with self._lock:
            if registry_refresh:
                self._manual_recheck.add(key)
            # A user refresh may have joined this flight after it started;
            # it still gets the manual recheck.
            joined_manual = key in self._manual_recheck
        models = await self._fetch(
            name, transport=transport, registry_refresh=joined_manual
        )
        snapshot = CatalogSnapshot(tuple(models), self._clock())
        # The generation check, the entry install, and the disk write are
        # one critical section: ``invalidate`` runs in a worker thread, so
        # a write that straddled it could resurrect a deleted file.
        with self._lock:
            self._manual_recheck.discard(key)
            if self._generations.get(name, 0) == generation:
                self._entries[name] = (fingerprint, snapshot)
                superseded = False
            else:
                superseded = True
            if not superseded:
                self._write_disk(name, fingerprint, snapshot)
        return snapshot

    def _kick_registry_recheck(self, transport) -> None:
        """Start a detached manual models.dev recheck; never raises.

        ``load_index(refresh=True)`` applies the one-hour manual-refresh
        window, the failure backoff and the single in-flight check, so this
        never duplicates a request the flight itself is already making.
        """

        async def _recheck() -> None:
            try:
                await model_registry.load_index(transport, refresh=True)
            except Exception:  # noqa: BLE001 - never surface in the caller
                pass

        task = asyncio.ensure_future(_recheck())
        model_registry._BACKGROUND_TASKS.add(task)
        task.add_done_callback(model_registry._BACKGROUND_TASKS.discard)
        task.add_done_callback(model_registry._swallow_task_error)

    def _spawn_refresh(self, name, fingerprint, transport) -> asyncio.Task:
        """Schedule the background refresh as the flight for this key.

        Must be called with ``self._lock`` held. Later ``get`` calls
        (``refresh`` or not) join it through ``_flights`` instead of
        starting a second upstream fetch; the flight entry is also the
        dedupe that keeps a stale serve from arming two refreshes. The
        cleanup and generation guard match a foreground flight. Callers
        that await it see a failure as they would a foreground one; when
        nobody awaits, ``_land`` retrieves the exception so the task never
        leaks it — the old data keeps serving either way.
        """
        key = (name, fingerprint)
        generation = self._generations.get(name, 0)

        async def run():
            return await self._load(name, fingerprint, generation, transport)

        task = asyncio.ensure_future(run())
        _BACKGROUND_REFRESHES.add(task)
        task.add_done_callback(_BACKGROUND_REFRESHES.discard)
        task.add_done_callback(lambda done: self._land(key, done))
        self._flights[key] = task
        return task

    def _land(self, key, done: asyncio.Task) -> None:
        with self._lock:
            if self._flights.get(key) is done:
                del self._flights[key]
        if not done.cancelled():
            # Retrieve (and drop) a failure nobody awaited, so the loop
            # never logs "Task exception was never retrieved".
            done.exception()

    def invalidate(self, name: str | None = None) -> None:
        """Drop ``name``'s entry (every entry when ``None``) and its disk copy.

        Thread-safe: settings writers call it from ``asyncio.to_thread``.
        The deletes run under the same lock ``_load``'s critical section
        takes, so a write that is about to land cannot resurrect a file
        this call just removed.
        """
        with self._lock:
            if name is None:
                names = {*self._entries, *self._generations}
                names.update(key[0] for key in self._flights)
            else:
                names = {name}
            for each in names:
                self._entries.pop(each, None)
                self._generations[each] = self._generations.get(each, 0) + 1
            for key in [key for key in self._flights if key[0] in names]:
                del self._flights[key]
            for each in names:
                _drop_disk_snapshot(each)


_cache = DiscoveryCache()


async def cached_discover_models(
    name: str,
    *,
    refresh: bool = False,
    registry_refresh: bool = False,
    transport: "httpx.AsyncBaseTransport | None" = None,
) -> CatalogSnapshot:
    """Read ``name``'s catalog through the process-wide cache.

    ``refresh`` waits for a fresh catalog (joining an in-flight fetch);
    ``registry_refresh`` is for user-initiated calls only — automatic
    clients must leave it off so the models.dev check keeps its interval.
    """
    return await _cache.get(
        name,
        refresh=refresh,
        registry_refresh=registry_refresh,
        transport=transport,
    )


def invalidate_discovery(name: str | None = None) -> None:
    """Forget the cached catalog of ``name``, or of every backend."""
    _cache.invalidate(name)
