"""First-party model facts from the public models.dev catalog.

Custom OpenAI-compatible endpoints usually report only model IDs. The
registry matches each reported model to its own vendor entry on models.dev
(fetched once and cached) and takes the models.dev value over the endpoint's
for context, max output, modalities, reasoning levels and speed tiers;
fields the registry lacks keep the endpoint's value. Vendor data is
authoritative only as a ceiling: a user may still pick a smaller context
in KT, and built-in KT presets still outrank the registry. The request to
models.dev never carries any provider credentials.

The check cadence is deliberately gentle: at most one request per machine
per day, sent conditionally with the stored ETag so unchanged data costs a
304 with no body. Failures back off (10 min, doubling, capped at a day) and
that state persists on disk so restarts do not turn into a request burst.
A user-initiated catalog refresh may recheck early — after one hour, never
during backoff, and still conditionally. Nothing is fetched at startup or
on a timer: the registry is only contacted when a discovery needs it.
"""

import asyncio
import json
import math
import os
import tempfile
import time
from dataclasses import dataclass

from kohakuterrarium import __version__
from kohakuterrarium.launcher.outside.ways import came_from, ways_to
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.file.atomic import replace_file
from kohakuterrarium.utils.outside.clients import async_client
from kohakuterrarium.utils.file.look import stat_of

httpx = deferred_module("httpx")

_MODELS_DEV_URL = "https://models.dev/api.json"


def _is_test_network_block(exc: BaseException) -> bool:
    """Whether ``exc`` was raised by the test suite's socket audit guard.

    The guard's ``OSError`` text starts with ``network is blocked in tests``;
    httpx wraps it, so the check walks the cause chain.
    """
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        if isinstance(current, OSError) and str(current).startswith(
            "network is blocked in tests"
        ):
            return True
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return False


# Automatic check interval: one request per machine per day at most.
_CHECK_INTERVAL = 24 * 60 * 60.0
# Earliest a manual refresh may recheck after the last check.
_MANUAL_REFRESH_MIN_AGE = 60 * 60.0
# Failure backoff: starts at 10 minutes, doubles per consecutive failure,
# and is capped at the check interval. Persisted on disk.
_BACKOFF_START = 10 * 60.0
_FETCH_BUDGET = 30.0

# Disk cache: the parsed first-party subset, written atomically. A copy of
# any age serves immediately; one older than the TTL refreshes in the
# background while the stale data keeps serving.
_DISK_SUBDIR = "cache"
_DISK_FILENAME = "models-dev.json"

# Background refresh tasks, referenced so the loop cannot drop them early.
_BACKGROUND_TASKS: set = set()


def _swallow_task_error(task: asyncio.Task) -> None:
    """Retrieve-and-drop an un-awaited failure so the loop never logs it."""
    if not task.cancelled():
        task.exception()


# First-party providers only, in lookup order. ``alibaba`` goes last because
# DashScope also hosts kimi (moonshotai) and glm (zhipuai) models under the
# same IDs; the dedicated vendor entries win. No resellers or gateways.
_VENDOR_ORDER = (
    "openai",
    "anthropic",
    "google",
    "deepseek",
    "xai",
    "mistral",
    "moonshotai",
    "zhipuai",
    "minimax",
    "alibaba",
)


@dataclass(frozen=True)
class VendorModel:
    """First-party facts for one model ID.

    ``max_context`` is the vendor's total window (``limit.context``), not a
    reduced input-only budget. ``speed_tiers`` pairs a models.dev mode name
    (``fast``, ``ultrafast``) with the ``service_tier`` value it selects.
    """

    max_context: int | None
    max_output: int | None
    input_modalities: tuple[str, ...]
    output_modalities: tuple[str, ...]
    reasoning_levels: tuple[str, ...]
    speed_tiers: tuple[tuple[str, str], ...]


def _positive(value) -> int | None:
    return value if type(value) is int and value > 0 else None


def _modalities(modalities) -> tuple[tuple[str, ...], tuple[str, ...]]:
    if not isinstance(modalities, dict):
        return (), ()
    inputs = modalities.get("input")
    outputs = modalities.get("output")
    inputs = inputs if isinstance(inputs, list) else []
    outputs = outputs if isinstance(outputs, list) else []
    return (
        tuple(m.lower() for m in inputs if isinstance(m, str) and m),
        tuple(m.lower() for m in outputs if isinstance(m, str) and m),
    )


def _reasoning_levels(row) -> tuple[str, ...]:
    if row.get("reasoning") is not True:
        return ()
    options = row.get("reasoning_options")
    if not isinstance(options, list):
        return ()
    levels: list[str] = []
    for option in options:
        if not isinstance(option, dict) or option.get("type") != "effort":
            continue  # "toggle" and "budget_tokens" carry no level values.
        values = option.get("values")
        if not isinstance(values, list):
            continue
        for value in values:
            if isinstance(value, str):
                level = value.strip().lower()
                if level and level not in levels:
                    levels.append(level)
    return tuple(levels)


def _speed_tiers(row) -> tuple[tuple[str, str], ...]:
    """(mode, service_tier) pairs from ``experimental.modes``.

    Only ``fast`` and ``ultrafast`` modes whose body is exactly a
    ``service_tier`` string count; other modes (flex, pro) and providers
    with header-based speed options are ignored.
    """
    experimental = row.get("experimental")
    if not isinstance(experimental, dict):
        return ()
    modes = experimental.get("modes")
    if not isinstance(modes, dict):
        return ()
    tiers: list[tuple[str, str]] = []
    for name in ("fast", "ultrafast"):
        mode = modes.get(name)
        if not isinstance(mode, dict):
            continue
        provider = mode.get("provider")
        if not isinstance(provider, dict):
            continue
        body = provider.get("body")
        if not isinstance(body, dict) or set(body) != {"service_tier"}:
            continue
        tier = body.get("service_tier")
        if isinstance(tier, str) and tier:
            tiers.append((name, tier))
    return tuple(tiers)


def _vendor_model(row) -> VendorModel | None:
    """One indexable entry, or ``None`` when the row carries no useful facts."""
    if not isinstance(row, dict):
        return None
    limit = row.get("limit")
    limit = limit if isinstance(limit, dict) else {}
    max_context = _positive(limit.get("context"))
    max_output = _positive(limit.get("output"))
    input_modalities, output_modalities = _modalities(row.get("modalities"))
    reasoning_levels = _reasoning_levels(row)
    speed_tiers = _speed_tiers(row)
    if (
        max_context is None
        and max_output is None
        and not input_modalities
        and not output_modalities
        and not reasoning_levels
        and not speed_tiers
    ):
        return None
    return VendorModel(
        max_context=max_context,
        max_output=max_output,
        input_modalities=input_modalities,
        output_modalities=output_modalities,
        reasoning_levels=reasoning_levels,
        speed_tiers=speed_tiers,
    )


def _parse_catalog(payload) -> dict[str, VendorModel]:
    """A model-id index over the first-party providers, first vendor wins."""
    if not isinstance(payload, dict):
        return {}
    index: dict[str, VendorModel] = {}
    for vendor in _VENDOR_ORDER:
        provider = payload.get(vendor)
        if not isinstance(provider, dict):
            continue
        models = provider.get("models")
        if not isinstance(models, dict):
            continue
        for model_id, row in models.items():
            if not isinstance(model_id, str) or not model_id or model_id in index:
                continue
            entry = _vendor_model(row)
            if entry is not None:
                index[model_id] = entry
    return index


class _RegistryCache:
    """Process-level single-flight state for the models.dev catalog.

    The lock is created lazily per running event loop: a module-level
    ``asyncio.Lock`` binds to the first loop that contends for it and then
    breaks callers on other loops (the CLI and the test suite both use more
    than one ``asyncio.run`` in a process). All timestamps are wall-clock
    epoch seconds so they match the disk copy's.
    """

    def __init__(self) -> None:
        self._lock: asyncio.Lock | None = None
        self._lock_loop: asyncio.AbstractEventLoop | None = None
        # The single in-flight check for the running loop. Concurrent
        # ``load_index`` calls (the discovery prefetch plus the fills, or
        # concurrent discoveries) share it instead of each sending a
        # request and each recording a failure in the same burst.
        self._check_task: asyncio.Task | None = None
        self._check_task_loop: asyncio.AbstractEventLoop | None = None
        self.index: dict[str, VendorModel] | None = None
        # Time and size of a disk copy that held no index; None: there is no file.
        self.useless: tuple[int, int] | None = None
        # Wall-clock epoch seconds of the last successful body download.
        self.fetched_at: float | None = None
        # Wall-clock epoch seconds of the last check (200 or 304).
        self.checked_at: float | None = None
        # The ETag of the stored body, sent as If-None-Match on rechecks.
        self.etag: str | None = None
        # Backoff deadline (wall-clock epoch) after consecutive failures;
        # doubled per failure, capped at the check interval. Persisted.
        self.backoff: float | None = None
        # Consecutive failed checks; drives the doubling. Persisted.
        self.failures: int = 0

    def lock(self) -> asyncio.Lock:
        """A single-flight lock for the currently running event loop."""
        loop = asyncio.get_running_loop()
        if self._lock is None or self._lock_loop is not loop:
            self._lock = asyncio.Lock()
            self._lock_loop = loop
        return self._lock

    def reset(self) -> None:
        self._lock = None
        self._lock_loop = None
        self._check_task = None
        self._check_task_loop = None
        self.index = None
        self.useless = None
        self.fetched_at = None
        self.checked_at = None
        self.etag = None
        self.backoff = None
        self.failures = 0


_cache = _RegistryCache()


def reset() -> None:
    """Forget the cached catalog; the next call re-reads the disk copy."""
    _cache.reset()


def _cached_or_empty() -> dict[str, VendorModel]:
    """The serving index (stale allowed), or ``{}`` when nothing is cached."""
    return _cache.index if _cache.index is not None else {}


def _in_backoff(now: float) -> bool:
    return _cache.backoff is not None and now < _cache.backoff


def _due_for_check(now: float, *, refresh: bool) -> bool:
    """Whether a request to models.dev is allowed right now.

    Automatic loads wait out the check interval; a manual refresh may
    recheck once the copy is an hour old. Backoff gates both.
    """
    if _in_backoff(now):
        return False
    checked = _cache.checked_at
    if checked is None:
        return True
    age = now - checked
    interval = _MANUAL_REFRESH_MIN_AGE if refresh else _CHECK_INTERVAL
    return age >= interval


def disk_cache_path():
    """The disk copy of the parsed first-party subset, under KT's cache dir."""
    return config_path() / _DISK_SUBDIR / _DISK_FILENAME


def _model_to_row(entry: VendorModel) -> dict:
    return {
        "max_context": entry.max_context,
        "max_output": entry.max_output,
        "input_modalities": list(entry.input_modalities),
        "output_modalities": list(entry.output_modalities),
        "reasoning_levels": list(entry.reasoning_levels),
        "speed_tiers": [list(pair) for pair in entry.speed_tiers],
    }


def _finite_time(value) -> float | None:
    """A positive finite epoch second; anything else counts as corrupt."""
    if type(value) not in (int, float):
        return None
    seconds = float(value)
    return seconds if math.isfinite(seconds) and seconds > 0 else None


def _model_from_row(row) -> VendorModel | None:
    if not isinstance(row, dict):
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
    entry = VendorModel(
        max_context=_int(row.get("max_context")),
        max_output=_int(row.get("max_output")),
        input_modalities=_strs(row.get("input_modalities")),
        output_modalities=_strs(row.get("output_modalities")),
        reasoning_levels=_strs(row.get("reasoning_levels")),
        speed_tiers=tiers,
    )
    if (
        entry.max_context is None
        and entry.max_output is None
        and not entry.input_modalities
        and not entry.output_modalities
        and not entry.reasoning_levels
        and not entry.speed_tiers
    ):
        return None
    return entry


def _write_disk() -> None:
    """Atomically persist the subset and its metadata; errors are ignored."""
    try:
        payload = json.dumps(
            {
                "fetched_at": _cache.fetched_at,
                "checked_at": _cache.checked_at,
                "etag": _cache.etag,
                "failures": _cache.failures,
                "backoff": _cache.backoff if _cache.failures else None,
                "models": {
                    k: _model_to_row(v) for k, v in (_cache.index or {}).items()
                },
            }
        )
        path = disk_cache_path()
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


def _read_disk() -> bool:
    """Load the persisted subset and metadata into memory, if any.

    Unreadable, corrupt, or unknown-shaped files are ignored silently.
    Returns whether a usable index was installed.
    """
    try:
        path = disk_cache_path()
        if not path.is_file():
            return False
        with open(path, encoding="utf-8") as stream:
            payload = json.load(stream)
        if not isinstance(payload, dict):
            return False
        fetched_at = _finite_time(payload.get("fetched_at"))
        models = payload.get("models")
        if fetched_at is None or not isinstance(models, dict):
            return False
        index: dict[str, VendorModel] = {}
        for model_id, row in models.items():
            if not isinstance(model_id, str):
                continue
            entry = _model_from_row(row)
            if entry is not None:
                index[model_id] = entry
        _cache.index = index
        _cache.fetched_at = fetched_at
        # A checked_at in the future (clock skew) must not block checks for
        # longer than the normal interval, so cap it at now.
        checked_at = _finite_time(payload.get("checked_at"))
        _cache.checked_at = (
            min(checked_at, time.time()) if checked_at is not None else None
        )
        etag = payload.get("etag")
        _cache.etag = etag if isinstance(etag, str) and etag else None
        backoff = _finite_time(payload.get("backoff"))
        _cache.backoff = (
            min(backoff, time.time() + _CHECK_INTERVAL) if backoff is not None else None
        )
        failures = payload.get("failures")
        _cache.failures = failures if type(failures) is int and failures > 0 else 0
        return True
    except Exception:
        return False


async def load_index(
    transport: "httpx.AsyncBaseTransport | None" = None,
    *,
    refresh: bool = False,
) -> dict[str, VendorModel]:
    """The model-id index, or ``{}`` on any failure. Never raises.

    The registry is checked lazily — only when a discovery needs it — and
    at most once per ``_CHECK_INTERVAL`` (a manual catalog refresh may
    recheck after ``_MANUAL_REFRESH_MIN_AGE``, never during backoff). A
    request carries the stored ETag as ``If-None-Match``: a 304 keeps the
    index and only records the check. The disk copy serves a cold process
    immediately; when a check is due it happens in the background while
    the stale data keeps serving (with no disk copy the download is
    awaited here within the budget). Failures keep the old data serving
    and double the backoff, persisted so restarts stay gentle too.

    One in-flight check per loop: concurrent callers (a discovery's
    prefetch plus its fills, or concurrent discoveries) share a single
    request instead of each sending one.
    """
    if _cache.index is None:
        if not _read_disk():
            return await _load_and_wait(transport, refresh=refresh)
    if not _due_for_check(time.time(), refresh=refresh):
        return _cached_or_empty()
    # A check is due. With data already serving it happens in the
    # background; a cold process with no data at all must wait for it.
    if _cache.index:
        await _check_async(transport)
        return _cached_or_empty()
    return await _load_and_wait(transport, refresh=refresh)


async def _check_async(transport: "httpx.AsyncBaseTransport | None") -> None:
    """Start (or share) the one in-flight background check; never raises.

    The task is remembered on the cache, bound to the running loop, and
    cleared when it lands; a caller that needs the data now shares it via
    ``_running_check`` instead of sending a parallel request. This path
    returns without waiting: the stale index keeps serving meanwhile.
    """
    try:
        if _running_check() is not None:
            return
        task = asyncio.ensure_future(_check(transport))
        _cache._check_task = task
        _cache._check_task_loop = asyncio.get_running_loop()
        _BACKGROUND_TASKS.add(task)

        def _clear(done):
            _BACKGROUND_TASKS.discard(task)
            if _cache._check_task is done:
                _cache._check_task = None
                _cache._check_task_loop = None
            # Retrieve (and drop) a failure nobody awaited, so the loop
            # never logs "Task exception was never retrieved".
            if not done.cancelled():
                done.exception()

        task.add_done_callback(_clear)
    except Exception:
        pass


def _running_check() -> asyncio.Task | None:
    """The in-flight check for the running loop, if any."""
    task = _cache._check_task
    if task is None or task.done():
        return None
    if _cache._check_task_loop is not asyncio.get_running_loop():
        return None
    return task


async def _load_and_wait(
    transport: "httpx.AsyncBaseTransport | None",
    *,
    refresh: bool = False,
) -> dict[str, VendorModel]:
    """Check the registry under the single-flight lock, awaiting the budget.

    Callers that need the data now (no index serving) share the running
    check instead of each sending one; ``refresh=True`` re-checks whether
    the flag changed while a check started without it.
    """
    try:
        async with _cache.lock():
            # Another caller's check may have landed while this one waited
            # for the lock; re-evaluate before sending anything.
            if not _due_for_check(time.time(), refresh=refresh):
                return _cached_or_empty()
            task = _running_check()
            if task is not None:
                await asyncio.shield(task)
                return _cached_or_empty()
            task = asyncio.ensure_future(_check(transport))
            _cache._check_task = task
            _cache._check_task_loop = asyncio.get_running_loop()
            _BACKGROUND_TASKS.add(task)

            def _clear(done):
                _BACKGROUND_TASKS.discard(task)
                if _cache._check_task is done:
                    _cache._check_task = None
                    _cache._check_task_loop = None
                if not done.cancelled():
                    done.exception()

            task.add_done_callback(_clear)
            await asyncio.shield(task)
            return _cached_or_empty()
    except Exception as exc:
        if _is_test_network_block(exc):
            # A real models.dev request the test forgot to mock; surface it
            # loudly instead of swallowing it as a registry failure.
            raise exc
        # Lock acquisition or the check itself failing must not raise either.
        return _cached_or_empty()


async def _check(transport: "httpx.AsyncBaseTransport | None") -> None:
    """One conditional request; updates memory and disk or the backoff.

    Raises nothing: network failure, timeout, non-2xx, or an invalid
    payload keeps the previous index serving and extends the backoff.
    """
    try:
        headers = {}
        if _cache.etag:
            headers["If-None-Match"] = _cache.etag
        async with async_client(
            timeout=httpx.Timeout(20.0, connect=5.0),
            follow_redirects=False,
            headers={"User-Agent": f"KohakuTerrarium/{__version__}"},
            transport=transport,
        ) as client:
            response = await _by_some_way(client, headers)
    except Exception as exc:
        if _is_test_network_block(exc):
            # The test-suite socket guard blocked a real models.dev request
            # this test forgot to mock; surface it loudly instead of letting
            # it masquerade as a registry failure with a doubled backoff.
            raise exc
        _record_failure()
        return
    now = time.time()
    if response.status_code == 304:
        # Unchanged: keep the stored index, just record the check.
        _cache.checked_at = now
        _cache.backoff = None
        _cache.failures = 0
        _write_disk()
        return
    if response.status_code != 200:
        _record_failure()
        return
    try:
        payload = await asyncio.to_thread(response.json)
        index = _parse_catalog(payload)
    except Exception:
        _record_failure()
        return
    _cache.index = index
    _cache.fetched_at = now
    _cache.checked_at = now
    _cache.etag = response.headers.get("ETag") or None
    _cache.backoff = None
    _cache.failures = 0
    _write_disk()


async def _by_some_way(client, headers: dict[str, str]):
    """The answer of models.dev, or of the copy at KT's own address."""
    ways = await asyncio.to_thread(ways_to, _MODELS_DEV_URL, checked=False)
    for way in ways:
        try:
            asked = client.get(way, headers=headers)
            response = await asyncio.wait_for(asked, timeout=_FETCH_BUDGET)
        except Exception as exc:
            if way == ways[-1] or _is_test_network_block(exc):
                raise
            continue
        if response.status_code in (200, 304) or way == ways[-1]:
            await asyncio.to_thread(came_from, _MODELS_DEV_URL, way)
            return response


def _record_failure() -> None:
    """Double the backoff window; the old data (if any) keeps serving."""
    now = time.time()
    _cache.failures += 1
    window = min(_BACKOFF_START * 2 ** (_cache.failures - 1), _CHECK_INTERVAL)
    _cache.backoff = now + window
    # Persisted synchronously: the window is what keeps a restart gentle,
    # and a fire-and-forget executor write can outlive the event loop.
    _write_disk()


def lookup(index: dict[str, VendorModel], model_id: str) -> VendorModel | None:
    """Exact, lower-case, and last-path-segment lookups for one model ID."""
    tail = model_id.rsplit("/", 1)[-1]
    candidates = (model_id, model_id.lower(), tail, tail.lower())
    for candidate in dict.fromkeys(candidates):
        entry = index.get(candidate)
        if entry is not None:
            return entry
    return None


def known_model(model_id: str) -> VendorModel | None:
    """What the saved catalog says about ``model_id``; never asks the network."""
    if _cache.index is None:
        stat = stat_of(disk_cache_path())
        stamp = stat and (stat.st_mtime_ns, stat.st_size)
        if stamp != _cache.useless and not _read_disk():
            _cache.useless = stamp
    return lookup(_cached_or_empty(), model_id)
