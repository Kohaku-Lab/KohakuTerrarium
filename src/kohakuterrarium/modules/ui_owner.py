"""The UI-owner interface: how a module talks to the dashboard UI it owns.

Any module kind may own UI contributions: a package (process-wide), or a
plugin, tool or trigger living on one creature. An owner optionally
implements::

    def ui_state(self[, context=None]) -> dict             # sync or async
    def ui_call(self, action, args[, context=None]) -> Any # sync or async
    self.ui_emit(event, data, user_id=None)               # injected push

``context`` is passed when the method accepts it. Owners raise
:class:`OwnerArgumentError` for bad input and :class:`OwnerForbiddenError`
when the caller may not do this; anything else counts as an owner failure.
``ui_emit`` is a no-op until a UI subscriber resolves the owner. Emitting
``"state"`` replaces the UI's ``state``.
"""

import asyncio
import inspect
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError, KTError, NotFoundError
from kohakuterrarium.utils.plugin_data import plugin_data_dir

UI_OWNER_KINDS: tuple[str, ...] = ("package", "plugin", "tool", "trigger")
RUNTIME_OWNER_KINDS: tuple[str, ...] = ("plugin", "tool", "trigger")


class OwnerNotLoadedError(NotFoundError):
    """No live instance of the addressed owner exists in the requested scope."""


class OwnerHasNoUIError(NotFoundError):
    """The owner exists but implements neither ``ui_state`` nor ``ui_call``."""


class OwnerArgumentError(InvalidRequestError):
    """Raised by an owner for a bad action or bad arguments (HTTP 400)."""


class OwnerForbiddenError(KTError):
    """Raised by an owner when the caller may not do this (HTTP 403)."""


class OwnerFailedError(KTError):
    """An owner method raised something other than the two errors above."""


@dataclass(frozen=True)
class UICallContext:
    """Who is calling an owner; passed as ``context=`` to ``ui_state`` / ``ui_call``.

    ``multi_user`` tells a single-user host (False) from multi-user mode,
    where ``user_id`` is ``None`` for an anonymous caller. ``is_admin`` says
    whether the caller passes the server's administrator check. ``account_dir``
    holds the caller's data on the machine that runs the owner; ``None`` is the
    config directory. ``node`` reaches the functions of a package's ``ui.node``
    module; only the handler of a package has it.
    """

    user_id: int | None
    role: str
    owner: str
    creature_id: str
    multi_user: bool
    is_admin: bool
    account_dir: str | None = None
    node: Any = field(default=None, repr=False, compare=False)

    @property
    def data_dir(self) -> Path:
        """The caller's folder for the owner's files, created when missing.

        A plugin finds the same folder at ``PluginContext.data_dir()``.
        """
        return plugin_data_dir(self.account_dir, parse_owner(self.owner)[1])


class UIOwnerMixin:
    """Gives every module a safe ``ui_emit`` before a UI publisher is bound."""

    def ui_emit(self, event: str, data: Any = None, user_id: int | None = None) -> None:
        """Push ``event`` to UI subscribers; ``user_id`` targets one L4 user."""
        publisher = self.__dict__.get("_ui_publisher")
        if publisher is not None:
            publisher(event, data, user_id)


def parse_owner(owner: str) -> tuple[str, str]:
    """Split ``"<kind>:<name>"``; raise for an unknown kind or empty name."""
    kind, sep, name = str(owner or "").partition(":")
    if not sep or kind not in UI_OWNER_KINDS or not name.strip():
        raise InvalidRequestError(
            f"owner {owner!r} must be '<kind>:<name>' with kind in {list(UI_OWNER_KINDS)}"
        )
    return kind, name.strip()


def bind_publisher(instance: Any, publisher: Callable[..., None]) -> None:
    """Route ``instance.ui_emit`` to ``publisher(event, data, user_id)``."""
    instance.__dict__["_ui_publisher"] = publisher
    if not isinstance(instance, UIOwnerMixin):
        instance.ui_emit = lambda event, data=None, user_id=None: publisher(
            event, data, user_id
        )


def has_ui(instance: Any) -> bool:
    return callable(getattr(instance, "ui_state", None)) or callable(
        getattr(instance, "ui_call", None)
    )


def accepts_context(method: Any) -> bool:
    """True when ``method`` takes a ``context`` argument (or ``**kwargs``)."""
    try:
        params = inspect.signature(method).parameters.values()
    except (TypeError, ValueError):
        return False
    return any(
        p.name == "context" or p.kind is inspect.Parameter.VAR_KEYWORD for p in params
    )


async def _invoke(method: Any, *args: Any, context: Any = None) -> Any:
    """Run an owner method; foreign exceptions become :class:`OwnerFailedError`."""
    kwargs = {"context": context} if accepts_context(method) else {}
    try:
        value = method(*args, **kwargs)
        return await value if inspect.isawaitable(value) else value
    except (OwnerArgumentError, OwnerForbiddenError):
        raise
    except Exception as e:
        raise OwnerFailedError(f"{type(e).__name__}: {e}") from e


async def owner_state(instance: Any, context: Any = None) -> dict:
    """The owner's current UI state (``{}`` when it has only ``ui_call``)."""
    if not has_ui(instance):
        raise OwnerHasNoUIError("owner exposes no UI interface")
    getter = getattr(instance, "ui_state", None)
    if not callable(getter):
        return {}
    state = await _invoke(getter, context=context)
    return state if isinstance(state, dict) else {"value": state}


async def owner_call(
    instance: Any, action: str, args: dict | None, context: Any = None
) -> Any:
    """Run ``ui_call(action, args)``; ``context`` is passed when accepted."""
    if not has_ui(instance):
        raise OwnerHasNoUIError("owner exposes no UI interface")
    handler = getattr(instance, "ui_call", None)
    if not callable(handler):
        raise InvalidRequestError("owner accepts no UI actions")
    return await _invoke(handler, action, args or {}, context=context)


def resolve_runtime_owner(agent: Any, kind: str, name: str) -> Any:
    """The live plugin / tool / trigger called ``name`` on ``agent``, or raise."""
    instance = None
    if kind == "plugin":
        plugins = getattr(agent, "plugins", None)
        if plugins is not None and plugins.is_enabled(name):
            instance = plugins.get_plugin(name)
    elif kind == "tool":
        registry = getattr(agent, "registry", None)
        instance = registry.get_tool(name) if registry is not None else None
    elif kind == "trigger":
        manager = getattr(agent, "trigger_manager", None)
        instance = manager.get_trigger(name) if manager is not None else None
        if instance is None and manager is not None:
            instance = next(
                (
                    t
                    for t in manager.iter_triggers()
                    if getattr(t, "ui_name", "") == name
                ),
                None,
            )
    if instance is None:
        raise OwnerNotLoadedError(f"{kind}:{name} is not loaded on this creature")
    return instance


@dataclass(frozen=True)
class _Subscriber:
    loop: asyncio.AbstractEventLoop
    deliver: Any
    user_id: int | None
    multi_user: bool


class OwnerEventBus:
    """Process-wide fan-out from ``ui_emit`` to WebSocket subscribers.

    Package keys are shared by every user of the host: a push targeted with
    ``user_id`` reaches only that user's subscribers, and an untargeted push
    reaches only single-user subscribers. Runtime keys already belong to one
    user's engine, so their pushes reach every subscriber of the key.
    """

    def __init__(self) -> None:
        self._subs: dict[tuple, dict[int, _Subscriber]] = {}
        self._lock = threading.Lock()
        self._next = 0

    def subscribe(
        self,
        key: tuple,
        deliver: Any,
        *,
        user_id: int | None = None,
        multi_user: bool = False,
    ) -> int:
        """Register ``deliver(event, data)`` on ``key``; runs on the caller's loop."""
        sub = _Subscriber(asyncio.get_running_loop(), deliver, user_id, multi_user)
        with self._lock:
            self._next += 1
            self._subs.setdefault(key, {})[self._next] = sub
            return self._next

    def unsubscribe(self, key: tuple, token: int) -> None:
        with self._lock:
            subs = self._subs.get(key)
            if subs is not None:
                subs.pop(token, None)
                if not subs:
                    self._subs.pop(key, None)

    def subscriber_count(self, key: tuple) -> int:
        with self._lock:
            return len(self._subs.get(key, {}))

    def publish(
        self, key: tuple, event: str, data: Any = None, user_id: int | None = None
    ) -> None:
        """Deliver to the matching subscribers of ``key``; safe from any thread."""
        with self._lock:
            targets = list(self._subs.get(key, {}).values())
        shared = bool(key) and key[0] == "package"
        for sub in targets:
            if shared:
                if user_id is not None and sub.user_id != user_id:
                    continue
                if user_id is None and sub.multi_user:
                    continue
            try:
                sub.loop.call_soon_threadsafe(sub.deliver, str(event), data)
            except RuntimeError:
                continue
