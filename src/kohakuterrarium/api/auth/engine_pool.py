"""Map user identities to isolated Terrarium engines.

The pool is the tenancy boundary; downstream Studio, Terrarium, and session code
remains single-tenant. Capacity pressure evicts the least recently used engine that
hosts no creatures; an engine with creatures is never stopped for being idle or for
capacity. The anonymous key preserves a shared-engine slot. A shared lock serializes
construction and registry mutation, while slow shutdown work runs after releasing it.
"""

import asyncio
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.auth.users import get_user_by_id
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.scope import FolderScope
from kohakuterrarium.utils.limits import Limits
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

if TYPE_CHECKING:
    from kohakuterrarium.terrarium import Terrarium


_ANONYMOUS_KEY = "_anon"


def _user_session_dir(user_id: int | None) -> Path:
    """Return the shared session directory or the user's isolated directory."""
    return (user_data_dir(user_id) or config_dir()) / "sessions"


def user_data_dir(user_id: int | None) -> Path | None:
    """The folder of a user's own data; ``None`` without an account."""
    return None if user_id is None else config_dir() / "users" / str(int(user_id))


def user_id_for_session_dir(path: str | Path) -> tuple[bool, int | None]:
    """Invert :func:`_user_session_dir`: ``(True, user_id)`` for a pool directory, else ``(False, None)``."""
    try:
        target = Path(path).expanduser().resolve(strict=False)
    except (OSError, RuntimeError, ValueError):
        return False, None
    if target == _user_session_dir(None).resolve(strict=False):
        return True, None
    users_root = (config_dir() / "users").resolve(strict=False)
    if target.name == "sessions" and target.parent.parent == users_root:
        try:
            return True, int(target.parent.name)
        except ValueError:
            return False, None
    return False, None


def _stored_user(user_id: int) -> User | None:
    """The account in the auth database; ``None`` when it cannot be read."""
    try:
        with connection() as conn:
            return get_user_by_id(conn, int(user_id))
    except Exception as e:
        logger.warning(
            "engine_pool: user role lookup failed", user_id=user_id, error=str(e)
        )
        return None


def user_is_admin(user_id: int | None) -> bool:
    """Return whether ``user_id`` is an active admin in the auth database."""
    user = _stored_user(user_id) if user_id is not None else None
    return user is not None and user.is_active and user.role == "admin"


def user_is_limited(user_id: int | None) -> bool:
    """Whether ``user_id`` is a limited account, or one that cannot be found."""
    if user_id is None:
        return False
    user = _stored_user(user_id)
    return user is None or user.limited


class EnginePool:
    """Own per-user Terrarium instances from app startup through shutdown."""

    def __init__(
        self,
        *,
        max_active: int = 10,
        drive_resolver: Callable[[], dict[str, Any]] | None = None,
        admin_resolver: Callable[[int | None], bool] | None = None,
        limited_resolver: Callable[[int | None], bool] | None = None,
        limits_resolver: Callable[[int | None], Limits] | None = None,
    ) -> None:
        self._max_active = max(1, int(max_active))
        # Resolve a fresh immutable Drive policy for each engine so users never
        # share registration or configuration instances.
        self._drive_resolver = drive_resolver
        # Decides an engine's host_resources flag when the caller passes no role.
        self._admin_resolver = admin_resolver
        # Decides whether an engine is limited when the caller does not say.
        self._limited_resolver = limited_resolver
        # The limits of a limited account's creatures; without it no folder is open.
        self._limits_resolver = limits_resolver
        # The event loop the engines run in, once the app has started.
        self.loop: asyncio.AbstractEventLoop | None = None
        self._engines: dict[str, Terrarium] = {}
        self._last_used: dict[str, float] = {}
        # A threading lock supports synchronous dependency and CLI callers without
        # forcing the service-resolution graph to become asynchronous.
        self._lock = threading.Lock()
        # The clock is replaceable so recency ordering can be deterministic.
        self._monotonic = time.monotonic

    # Engine lookup and lifecycle operations.

    def get_or_create(
        self,
        user_id: int | None,
        *,
        is_admin: bool | None = None,
        limited: bool | None = None,
    ) -> "Terrarium":
        """Return the user's engine, touching LRU state and evicting at capacity.

        Only admin users' engines get ``host_resources=True``; the creatures of a
        ``limited`` account get limits. ``None`` asks the pool's resolver for either.
        Both are refreshed on every call so a change applies to the live engine. The
        engine of an account that the caller says is limited now is replaced, which
        stops its creatures.
        """
        key = self._key(user_id)
        host_resources = self._host_resources_for(user_id, is_admin)
        limits = self._limits_for(user_id, limited)
        engine_to_shut_down: Terrarium | None = None
        with self._lock:
            live = self._engines.get(key)
            if limited and live is not None and getattr(live, "limits", None) is None:
                engine_to_shut_down = self._evict_key_locked(key)
            if key in self._engines:
                # Reinsert recency state so dict order breaks equal-clock ties in LRU
                # order; monotonic timestamps can repeat on some platforms.
                del self._last_used[key]
                self._last_used[key] = self._monotonic()
                engine = self._engines[key]
                setter = getattr(engine, "set_host_resources", None)
                if callable(setter):
                    setter(host_resources)
                if limits is not None or getattr(engine, "limits", None) is not None:
                    engine.set_limits(limits)
                return engine

            if engine_to_shut_down is None and len(self._engines) >= self._max_active:
                engine_to_shut_down = self._evict_oldest_idle_locked()

            session_dir = _user_session_dir(user_id)
            session_dir.mkdir(parents=True, exist_ok=True)
            from kohakuterrarium import Terrarium

            drive_kwargs = self._drive_resolver() if self._drive_resolver else {}
            data_dir = user_data_dir(user_id)
            engine = Terrarium(
                session_dir=str(session_dir),
                data_dir=str(data_dir) if data_dir else None,
                host_resources=host_resources,
                limits=limits,
                **drive_kwargs,
            )
            self._engines[key] = engine
            self._last_used[key] = self._monotonic()
            logger.info(
                "engine_pool: spawned engine",
                user_id=user_id,
                session_dir=str(session_dir),
                live_count=len(self._engines),
            )
        # Shutdown may close sessions and join tasks, so it must not hold the pool lock.
        if engine_to_shut_down is not None:
            self._shut_down(engine_to_shut_down)
        return engine

    def _shut_down(self, engine: "Terrarium") -> None:
        """Stop an engine in the loop its creatures run in, when that is known."""
        loop = self.loop
        if loop is not None and loop.is_running():
            asyncio.run_coroutine_threadsafe(_try_shutdown_async(engine), loop)
        else:
            _try_shutdown_sync(engine)

    def _limits_for(self, user_id: int | None, limited: bool | None) -> Limits | None:
        if limited is None and self._limited_resolver is not None:
            limited = self._limited_resolver(user_id)
        if not limited:
            return None
        if self._limits_resolver is None:
            return Limits(FolderScope)
        return self._limits_resolver(user_id)

    def peek(self, user_id: int | None) -> "Terrarium | None":
        """Return the user's live engine without creating or touching it."""
        with self._lock:
            return self._engines.get(self._key(user_id))

    def _host_resources_for(self, user_id: int | None, is_admin: bool | None) -> bool:
        if user_id is None:
            return False
        if is_admin is not None:
            return bool(is_admin)
        if self._admin_resolver is None:
            return False
        try:
            return bool(self._admin_resolver(user_id))
        except Exception as e:
            logger.warning(
                "engine_pool: admin resolver failed; denying host resources",
                user_id=user_id,
                error=str(e),
                exc_info=True,
            )
            return False

    def evict(self, user_id: int | None) -> bool:
        """Force-evict an engine.  Returns True if one was torn down."""
        key = self._key(user_id)
        with self._lock:
            engine = self._evict_key_locked(key)
        if engine is None:
            return False
        self._shut_down(engine)
        return True

    def evict_others(self, keep: "Terrarium | None") -> list[int | None]:
        """Evict all engines except ``keep`` so they rebuild with current policy.

        The returned identifiers include ``None`` for the anonymous shared slot.
        """
        with self._lock:
            victims = [k for k, e in self._engines.items() if e is not keep]
            engines = [self._evict_key_locked(k) for k in victims]
        for engine in engines:
            if engine is not None:
                _try_shutdown_sync(engine)
        return [None if k == _ANONYMOUS_KEY else int(k) for k in victims]

    def evict_all(self) -> int:
        """Remove every engine and start best-effort shutdown without awaiting it."""
        with self._lock:
            keys = list(self._engines)
            engines = [self._evict_key_locked(k) for k in keys]
        for engine in engines:
            if engine is not None:
                _try_shutdown_sync(engine)
        return len(keys)

    async def evict_all_async(self) -> int:
        """Remove every engine and await shutdown before the event loop closes."""
        with self._lock:
            keys = list(self._engines)
            engines = [self._evict_key_locked(k) for k in keys]
        for engine in engines:
            if engine is not None:
                await _try_shutdown_async(engine)
        return len(keys)

    def live_user_ids(self) -> list[int | None]:
        """Snapshot of currently-pooled user ids.  Diagnostic only."""
        return [None if k == _ANONYMOUS_KEY else int(k) for k in self._engines]

    # Locked registry primitives.

    def _key(self, user_id: int | None) -> str:
        if user_id is None:
            return _ANONYMOUS_KEY
        return str(int(user_id))

    def _evict_oldest_idle_locked(self) -> "Terrarium | None":
        """Remove the least-recently-used engine that hosts no creatures.

        The caller shuts the engine down unlocked. When every engine hosts
        creatures, none is removed and the pool grows past ``max_active``.
        """
        idle = [k for k in self._last_used if not self._engines[k].list_creatures()]
        if not idle:
            logger.warning(
                "engine_pool: over capacity, every engine hosts creatures",
                live_count=len(self._engines),
                max_active=self._max_active,
            )
            return None
        return self._evict_key_locked(min(idle, key=self._last_used.get))

    def _evict_key_locked(self, key: str) -> "Terrarium | None":
        engine = self._engines.pop(key, None)
        self._last_used.pop(key, None)
        if engine is not None:
            logger.info(
                "engine_pool: evicted engine",
                key=key,
                live_count=len(self._engines),
            )
        return engine


def _try_shutdown_sync(engine: "Terrarium") -> None:
    """Start sync or async engine shutdown without propagating cleanup failures."""
    shutdown = getattr(engine, "shutdown", None)
    if shutdown is None:  # pragma: no cover - production Terrarium always has shutdown
        return
    try:
        result = shutdown()
        if asyncio.iscoroutine(
            result
        ):  # pragma: no cover - timing-dependent path; covered by integration runs
            # Preserve non-blocking eviction when an event loop is already running.
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(result)
            except RuntimeError:
                # Without a running loop, shutdown must complete synchronously.
                asyncio.run(result)
    except Exception:  # pragma: no cover - defensive
        logger.exception("engine_pool: shutdown raised")


async def _try_shutdown_async(engine: "Terrarium") -> None:
    """Await engine shutdown so lifecycle teardown completes before loop closure."""
    shutdown = getattr(engine, "shutdown", None)
    if shutdown is None:  # pragma: no cover - production Terrarium always has shutdown
        return
    try:
        result = shutdown()
        if asyncio.iscoroutine(result):
            await result
    except Exception:  # pragma: no cover - defensive
        logger.exception("engine_pool: async shutdown raised")


__all__ = ["EnginePool", "_user_session_dir", "user_id_for_session_dir"]
