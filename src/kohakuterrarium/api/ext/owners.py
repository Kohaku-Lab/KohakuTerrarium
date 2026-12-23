"""Resolve a UI owner reference to something a request can read, call and follow.

``package:<pkg>`` is the package's process-wide ``ui.handler`` instance on
this host. ``plugin:`` / ``tool:`` / ``trigger:`` owners live on one creature
and are asked on the node that runs it: the creature must belong to the
requested session on the request's own service, which is per-user under
multi-user mode.
"""

import asyncio
import inspect
import threading
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, replace
from functools import partial
from typing import Any

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.ext.package_node import PackageNode
from kohakuterrarium.api.ext.policy import slot_enabled
from kohakuterrarium.api.routes.sessions_v2._helpers import resolve_creature_id
from kohakuterrarium.errors import InvalidRequestError, KTError
from kohakuterrarium.modules.ui_owner import (
    OwnerEventBus,
    OwnerHasNoUIError,
    OwnerNotLoadedError,
    UICallContext,
    accepts_context,
    bind_publisher,
    has_ui,
    owner_call,
    owner_state,
    parse_owner,
)
from kohakuterrarium.packages.slots.refs import import_package_ref
from kohakuterrarium.packages.slots.ui import (
    UISlot,
    get_package_ui,
    packages_declaring,
)
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class OwnerUnsupportedError(InvalidRequestError):
    """The owner lives where this host cannot reach it (e.g. another node)."""


class OwnerDisabledError(OwnerNotLoadedError):
    """The package contributing this owner's UI is disabled on this host."""


class OwnerNotMultiUserError(KTError):
    """A shared package owner that cannot tell users apart, on a multi-user host."""


# Ends one subscription.
Leave = Callable[[], Awaitable[None]]
Deliver = Callable[[str, Any], None]


BUS = OwnerEventBus()


async def close_handler(instance: Any) -> None:
    """Run a replaced handler's optional ``aclose()`` or ``close()`` hook."""
    for name in ("aclose", "close"):
        hook = getattr(instance, name, None)
        if callable(hook):
            try:
                result = hook()
                if inspect.isawaitable(result):
                    await result
            except Exception as e:
                logger.warning("UI handler close hook failed", hook=name, error=str(e))
            return


class PackageHandlers:
    """Process-wide ``ui.handler`` instances, one per package.

    An instance is rebuilt (and the old one closed) only when that
    package's own fingerprint changes.
    """

    def __init__(self) -> None:
        self._cache: dict[str, tuple[tuple, Any]] = {}
        self._lock = threading.Lock()

    async def get(self, slot: UISlot) -> Any:
        with self._lock:
            cached = self._cache.get(slot.package)
            if cached is not None and cached[0] == slot.fingerprint:
                return cached[1]
            handler_cls = import_package_ref(
                slot.package, slot.handler, reload=cached is not None
            )
            instance = handler_cls()
            self._cache[slot.package] = (slot.fingerprint, instance)
        if cached is not None:
            await close_handler(cached[1])
        return instance


HANDLERS = PackageHandlers()


def _sent_context(context: UICallContext) -> dict[str, Any]:
    """``context`` for the node of a creature, which has folders of its own."""
    sent = asdict(context)
    del sent["account_dir"], sent["node"]
    return sent


@dataclass(frozen=True)
class PackageOwner:
    """A package's handler, which every user of this host shares."""

    owner: str
    instance: Any
    key: tuple
    node: PackageNode
    creature_id: str = ""

    def _with_node(self, context: UICallContext) -> UICallContext:
        return replace(context, node=self.node)

    async def state(self, context: UICallContext) -> Any:
        return await owner_state(self.instance, self._with_node(context))

    async def call(
        self, action: str, args: dict[str, Any], context: UICallContext
    ) -> Any:
        return await owner_call(self.instance, action, args, self._with_node(context))

    async def follow(
        self, deliver: Deliver, lost: Callable[[Exception], None], context: Any
    ) -> Leave:
        """Pass every push to ``deliver``; the owner may refuse the caller."""
        await owner_state(self.instance, self._with_node(context))
        token = BUS.subscribe(
            self.key, deliver, user_id=context.user_id, multi_user=context.multi_user
        )

        async def leave() -> None:
            BUS.unsubscribe(self.key, token)

        return leave


@dataclass(frozen=True)
class CreatureOwner:
    """A plugin, tool or trigger, asked on the node of its creature."""

    owner: str
    creature_id: str
    service: Any

    async def state(self, context: UICallContext) -> Any:
        return await self._ask("owners.state", {}, context)

    async def call(
        self, action: str, args: dict[str, Any], context: UICallContext
    ) -> Any:
        return await self._ask("owners.call", {"action": action, "args": args}, context)

    async def _ask(
        self, name: str, args: dict[str, Any], context: UICallContext
    ) -> Any:
        try:
            return await self.service.node_call(
                name,
                {**args, "context": _sent_context(context)},
                creature=self.creature_id,
            )
        except NodeOperationError as exc:
            raise OwnerUnsupportedError(str(exc)) from exc

    async def follow(
        self, deliver: Deliver, lost: Callable[[Exception], None], context: Any
    ) -> Leave:
        """Pass every push to ``deliver``; ``lost`` hears why they ended early."""
        try:
            stream = await self.service.node_stream(
                "owners.events",
                {"context": _sent_context(context)},
                creature=self.creature_id,
            )
        except NodeOperationError as exc:
            raise OwnerUnsupportedError(str(exc)) from exc

        async def pump() -> None:
            try:
                async for frame in stream:
                    deliver(frame["event"], frame["data"])
            except Exception as exc:
                lost(exc)

        task = asyncio.create_task(pump())

        async def leave() -> None:
            task.cancel()
            try:
                await asyncio.wait({task})
            finally:
                await stream.aclose()

        return leave


def _check_contributor_enabled(kind: str, name: str) -> None:
    """Refuse a runtime owner whose declaring package has its UI disabled."""
    for slot in packages_declaring(kind, name):
        if not slot_enabled(slot):
            raise OwnerDisabledError(
                f"{kind}:{name} belongs to package {slot.package}, whose UI is disabled"
            )


def _check_multi_user_safe(instance: Any, owner: str, auth_config: AuthConfig) -> None:
    """Under multi-user mode a shared owner must accept ``context`` everywhere."""
    if not auth_config.multi_user_enabled:
        return
    for name in ("ui_state", "ui_call"):
        method = getattr(instance, name, None)
        if callable(method) and not accepts_context(method):
            raise OwnerNotMultiUserError(
                f"{owner}.{name} does not accept context=, so it cannot tell "
                "users apart on a multi-user host"
            )


async def resolve_owner(
    service: Any,
    auth_config: AuthConfig,
    owner: str,
    session_id: str = "",
    creature_id: str = "",
    everyone: Callable[[], list[Any]] = list,
) -> PackageOwner | CreatureOwner:
    """Find the owner a request means, or say why it cannot be used.

    ``everyone`` gives the services of all accounts that run now.
    """
    kind, name = parse_owner(owner)
    if kind == "package":
        slot = get_package_ui(name)
        if slot is None or not slot_enabled(slot):
            raise OwnerNotLoadedError(f"package:{name} has no enabled UI")
        if not slot.handler:
            raise OwnerHasNoUIError(f"package:{name} declares no ui.handler")
        instance = await HANDLERS.get(slot)
        _check_multi_user_safe(instance, owner, auth_config)
        if not has_ui(instance):
            raise OwnerHasNoUIError(f"{owner} exposes no UI interface")
        key = ("package", name)
        bind_publisher(instance, partial(BUS.publish, key))
        return PackageOwner(owner, instance, key, PackageNode(name, service, everyone))
    if not session_id or not creature_id:
        raise InvalidRequestError(f"{owner} needs session_id and creature_id")
    _check_contributor_enabled(kind, name)
    cid = await resolve_creature_id(service, creature_id, session_id)
    return CreatureOwner(owner, cid, service)
