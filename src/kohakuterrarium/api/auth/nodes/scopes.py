"""The node of every account: its engine, its workers and its session folder.

An account sees its own node only; what is below ``api/`` knows no accounts. The
key of nobody serves callers without a login. When there are too many, the node that
was used longest ago and has neither creatures nor workers is stopped; one that has
some never is.
"""

import asyncio
import threading
import time
import weakref
from collections.abc import Callable
from concurrent.futures import Future
from functools import partial
from pathlib import Path
from typing import Any

from starlette.websockets import WebSocketState

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.accounts.users import get_user_by_id
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.node import make_node
from kohakuterrarium.errors import ConflictError
from kohakuterrarium.machines.node.host import HostNode
from kohakuterrarium.studio.sessions.live import live_sessions
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.utils.config_dir import config_dir, saved_sessions_dir
from kohakuterrarium.utils.file.scope import FolderScope
from kohakuterrarium.utils.limits import Limits
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_ANONYMOUS_KEY = "_anon"


def _user_session_dir(user_id: int | None) -> Path:
    """Return the shared session directory or the user's isolated directory."""
    data_dir = user_data_dir(user_id)
    return saved_sessions_dir() if data_dir is None else data_dir / "sessions"


def user_data_dir(user_id: int | None) -> Path | None:
    """The folder of a user's own data; ``None`` without an account."""
    return None if user_id is None else config_dir() / "users" / str(int(user_id))


def user_id_for_session_dir(path: str | Path) -> tuple[bool, int | None]:
    """Invert :func:`_user_session_dir`: ``(True, user_id)`` for the folder of an account, else ``(False, None)``."""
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
        logger.warning("an account could not be read", user_id=user_id, error=str(e))
        return None


def is_shut(user_id: int) -> bool:
    """Whether the account was deleted or is not active; not when nobody can tell."""
    try:
        with connection() as conn:
            user = get_user_by_id(conn, int(user_id))
        return user is None or not user.is_active
    except Exception as e:
        logger.warning("an account could not be read", user_id=user_id, error=str(e))
        return False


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


class AccountShutError(ConflictError, LookupError):
    """There is no node for an account that was deleted or is not active."""


def _is_open(socket: Any) -> bool:
    ended = WebSocketState.DISCONNECTED
    return ended not in (socket.client_state, socket.application_state)


class Scopes:
    """The nodes of all accounts, from the start of the server to its end."""

    def __init__(
        self,
        *,
        max_active: int = 10,
        drive_resolver: Callable[[], dict[str, Any]] | None = None,
        admin_resolver: Callable[[int | None], bool] | None = None,
        limited_resolver: Callable[[int | None], bool] | None = None,
        limits_resolver: Callable[[int | None], Limits] | None = None,
        rights_resolver: Callable[..., CommandAuthority | None] | None = None,
        folders_resolver: Callable[[int | None], Any] | None = None,
        shut_resolver: Callable[[int], bool] | None = None,
    ) -> None:
        self._max_active = max(1, int(max_active))
        # Gives each engine a Drive configuration of its own.
        self._drive_resolver = drive_resolver
        # Decides an engine's host_resources flag when the caller passes no role.
        self._admin_resolver = admin_resolver
        # Decides whether an account is limited when the caller does not say.
        self._limited_resolver = limited_resolver
        # The limits of a limited account's creatures; without it no folder is open.
        self._limits_resolver = limits_resolver
        # The rights an account has when a message it typed goes out after a wait.
        self._rights_resolver = rights_resolver
        # The folders of an account for sessions that come back by themselves.
        self._folders_resolver = folders_resolver
        # Decides whether an account gets no node any more.
        self._shut_resolver = shut_resolver
        # The event loop the engines run in, once the app has started.
        self.loop: asyncio.AbstractEventLoop | None = None
        # Called in that loop with the account a node was made for.
        self.on_made: list[Callable[[int | None], None]] = []
        self._nodes: dict[str, HostNode] = {}
        self._last_used: dict[str, float] = {}
        # The nodes that are being stopped.
        self._stopping: set[Future] = set()
        # The WebSockets each account has opened; those that ended are dropped.
        self._sockets: dict[str, weakref.WeakSet[Any]] = {}
        # Request dependencies ask from threads.
        self._lock = threading.Lock()
        self._monotonic = time.monotonic

    def get_or_create(
        self,
        user_id: int | None,
        *,
        is_admin: bool | None = None,
        limited: bool | None = None,
    ) -> HostNode:
        """The node of an account, made when it has none.

        Only the engine of an administrator gets ``host_resources=True``; the
        creatures of a ``limited`` account get limits. ``None`` asks the resolver for
        either. Both are refreshed on every call, so a change applies to the running
        engine. The node of an account that the caller says is limited now is
        replaced, which stops its creatures.

        Raises :class:`AccountShutError` instead of making one for an account that is
        shut, also when the caller has read the account before that.
        """
        key = self._key(user_id)
        host_resources = self._host_resources_for(user_id, is_admin)
        limits = self._limits_for(user_id, limited)
        retired: HostNode | None = None
        with self._lock:
            live = self._nodes.get(key)
            replaced = bool(limited and live is not None and not live.is_limited)
            if live is not None and not replaced:
                # Moved to the end, so that the order breaks a tie of the clock.
                del self._last_used[key]
                self._last_used[key] = self._monotonic()
                live.set_rights(host_resources, limits)
                live.wake()
                return live
            # Read under the lock of evict: a change that is written later evicts.
            if user_id is not None and self._shut_resolver is not None:
                if self._shut_resolver(user_id):
                    raise AccountShutError("This account is not active.")
            if replaced:
                retired = self._take_locked(key)
            elif len(self._nodes) >= self._max_active:
                retired = self._take_oldest_idle_locked()
            node = self._nodes[key] = self._make(user_id, host_resources, limits)
            self._last_used[key] = self._monotonic()
            logger.info(
                "a node was made for an account",
                user_id=user_id,
                session_dir=str(node.session_dir),
                live_count=len(self._nodes),
            )
        # Stopping closes sessions and joins tasks, so it does not hold the lock.
        if retired is not None:
            self._stop(retired)
        return node

    def _make(
        self, user_id: int | None, host_resources: bool, limits: Limits | None
    ) -> HostNode:
        session_dir = _user_session_dir(user_id)
        session_dir.mkdir(parents=True, exist_ok=True)
        data_dir = user_data_dir(user_id)
        node = make_node(
            session_dir,
            data_dir=str(data_dir) if data_dir else None,
            host_resources=host_resources,
            limits=limits,
            **(
                {"folders": partial(self._folders_resolver, user_id)}
                if self._folders_resolver
                else {}
            ),
            **(self._drive_resolver() if self._drive_resolver else {}),
        )
        if self._rights_resolver is not None:
            node.service.messages.renew = partial(self._rights_resolver, user_id)
        if self.loop is not None and self.loop.is_running():
            asyncio.run_coroutine_threadsafe(node.begin(), self.loop)
            for tell in self.on_made:
                self.loop.call_soon_threadsafe(tell, user_id)
        return node

    def _stop(self, node: HostNode) -> None:
        """Stop a node in the loop its creatures run in, when that is known."""
        if self.loop is not None and self.loop.is_running():
            stopping = asyncio.run_coroutine_threadsafe(node.stop(), self.loop)
            self._stopping.add(stopping)
            stopping.add_done_callback(self._stopping.discard)
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            asyncio.run(node.stop())
        else:
            loop.create_task(node.stop())

    async def all_stopped(self) -> None:
        """Wait for the nodes that are being stopped now."""
        if ends := [asyncio.wrap_future(one) for one in list(self._stopping)]:
            await asyncio.wait(ends)

    def _limits_for(self, user_id: int | None, limited: bool | None) -> Limits | None:
        if limited is None and self._limited_resolver is not None:
            limited = self._limited_resolver(user_id)
        if not limited:
            return None
        if self._limits_resolver is None:
            return Limits(FolderScope)
        return self._limits_resolver(user_id)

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
                "the role of an account is unknown; no host resources",
                user_id=user_id,
                error=str(e),
                exc_info=True,
            )
            return False

    def visited(self, user_id: int | None, socket: Any) -> None:
        """Count the account as here until its ``socket`` is closed."""
        with self._lock:
            self._sockets.setdefault(self._key(user_id), weakref.WeakSet()).add(socket)

    def unused(self, seconds: float) -> list[HostNode]:
        """The nodes nobody has asked for that long and nobody has a socket to."""
        now = self._monotonic()
        with self._lock:
            return [
                node
                for key, node in self._nodes.items()
                if now - self._last_used[key] >= seconds
                and not any(map(_is_open, self._sockets.get(key, ())))
            ]

    def peek(self, user_id: int | None) -> HostNode | None:
        """The running node of an account, without making or touching it."""
        with self._lock:
            return self._nodes.get(self._key(user_id))

    def evict(self, user_id: int | None) -> bool:
        """Stop the node of an account; whether it had one.

        Its sessions stay in the list of what runs, for when the account has one again.
        """
        with self._lock:
            node = self._take_locked(self._key(user_id))
        if node is None:
            return False
        self._stop(node)
        live_sessions().let_go(node.session_dir)
        return True

    def evict_others(self, keep: Any) -> list[int | None]:
        """Stop every node but the one of the service ``keep``; returns their accounts.

        They start again with the settings of that time.
        """
        with self._lock:
            keys = [key for key, one in self._nodes.items() if one.service is not keep]
            nodes = [self._take_locked(key) for key in keys]
        for node in nodes:
            self._stop(node)
        return [self._account(key) for key in keys]

    async def evict_all_async(self) -> int:
        """Stop every node and wait for it, before the event loop closes."""
        with self._lock:
            nodes = [self._take_locked(key) for key in list(self._nodes)]
        for node in nodes:
            await node.stop()
        return len(nodes)

    def live_services(self) -> list[Any]:
        """The services of the nodes that run now."""
        with self._lock:
            return [node.service for node in self._nodes.values()]

    def live_nodes(self) -> dict[int | None, HostNode]:
        """The nodes that run now, by account."""
        with self._lock:
            return {self._account(key): node for key, node in self._nodes.items()}

    def live_user_ids(self) -> list[int | None]:
        """The accounts that have a node now."""
        return [self._account(key) for key in list(self._nodes)]

    @staticmethod
    def _key(user_id: int | None) -> str:
        return _ANONYMOUS_KEY if user_id is None else str(int(user_id))

    @staticmethod
    def _account(key: str) -> int | None:
        return None if key == _ANONYMOUS_KEY else int(key)

    def _take_oldest_idle_locked(self) -> HostNode | None:
        """Take out the node used longest ago that has no creatures and no workers."""
        idle = [
            key
            for key in self._last_used
            if not self._nodes[key].has_creatures()
            and not self._nodes[key].has_workers()
        ]
        if not idle:
            logger.warning(
                "more accounts work at the same time than nodes are meant to run",
                live_count=len(self._nodes),
                max_active=self._max_active,
            )
            return None
        return self._take_locked(min(idle, key=self._last_used.get))

    def _take_locked(self, key: str) -> HostNode | None:
        self._last_used.pop(key, None)
        node = self._nodes.pop(key, None)
        if node is not None:
            logger.info(
                "the node of an account stops", key=key, live_count=len(self._nodes)
            )
        return node


__all__ = [
    "AccountShutError",
    "Scopes",
    "_user_session_dir",
    "is_shut",
    "user_data_dir",
    "user_id_for_session_dir",
    "user_is_admin",
    "user_is_limited",
]
