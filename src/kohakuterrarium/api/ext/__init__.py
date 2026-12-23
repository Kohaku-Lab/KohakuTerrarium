"""Public FastAPI helpers for package-provided extension routes.

A package's ``ui.api`` router is served under ``/api/ext/<package>/``.
Its routes use these dependencies instead of importing ``api.auth`` or
``api.deps`` directly, so the auth boundary stays inside ``api/``::

    from fastapi import APIRouter, Depends
    from kohakuterrarium.api.ext import package_node

    router = APIRouter()

    @router.get("/status")
    async def status(node=Depends(package_node)):
        return await node.call("status")
"""

from functools import partial
from typing import TYPE_CHECKING, Any

from fastapi import Depends, HTTPException, Request
from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.dependencies import (
    get_auth_config,
    get_optional_user,
    holds_admin_token,
    refuse_anonymous,
    verify_admin_token,
)
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.deps import get_service, live_services
from kohakuterrarium.api.ext.package_node import PackageNode
from kohakuterrarium.modules.ui_owner import (
    OwnerArgumentError,
    OwnerForbiddenError,
    UICallContext,
)
from kohakuterrarium.studio.node.sessions.here import directory_of
from kohakuterrarium.terrarium import LocalTerrariumService, TerrariumService
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.studio.studio import Studio

_studio = deferred("kohakuterrarium.studio.studio:Studio")

logger = get_logger(__name__)

EXT_PACKAGE_SCOPE_KEY = "kt.ext.package"
# The packages that were told about ``current_service``.
_warned: set[str] = set()


def caller_is_admin(conn: HTTPConnection, user: User | None) -> bool:
    """:func:`require_admin`'s rule as a boolean."""
    cfg = get_auth_config(conn)
    if cfg.multi_user_enabled:
        return user is not None and user.role == "admin"
    return not cfg.admin_token_enabled or holds_admin_token(conn)


def package_name(conn: HTTPConnection) -> str:
    """The installed-package name whose route is handling this request."""
    return str(conn.scope.get(EXT_PACKAGE_SCOPE_KEY, ""))


def current_user(
    user: User | None = Depends(get_optional_user),
) -> User | None:
    """The authenticated user under multi-user mode, otherwise ``None``."""
    return user


def require_user(
    conn: HTTPConnection,
    user: User | None = Depends(get_optional_user),
) -> User | None:
    """Reject anonymous callers when the host requires user accounts."""
    refuse_anonymous(conn, user)
    return user


def require_admin(
    request: Request,
    _admin_token: None = Depends(verify_admin_token),
    user: User | None = Depends(get_optional_user),
) -> None:
    """Gate a route on the admin role, or without accounts on the admin token."""
    cfg = get_auth_config(request)
    if cfg.multi_user_enabled and (user is None or user.role != "admin"):
        raise HTTPException(
            status_code=403,
            detail={"error": "admin_only", "message": "admin role required"},
        )


def current_service(
    service: TerrariumService = Depends(get_service),
) -> TerrariumService:
    """The Terrarium service for this request (per-user under multi-user mode)."""
    return service


def current_engine(
    conn: HTTPConnection,
    service: TerrariumService = Depends(get_service),
) -> Any:
    """The engine of this computer behind :func:`current_service`.

    It knows neither the creatures of connected machines nor, when the creatures run
    in a process of their own, those of this computer: then it refuses. Code in the
    ``ui.node`` module of a package gets the engine in both cases.
    """
    package = package_name(conn) or "an extension"
    if directory_of(service) is not None:
        raise HTTPException(
            status_code=501,
            detail={
                "error": "engine_elsewhere",
                "message": (
                    f"This version of {package} cannot reach the creatures, because "
                    "they run in a process of their own. Update it, or choose 'In the "
                    "server' in Settings, Creature runtime. For its author: move what "
                    "uses the engine to the module that ui.node names."
                ),
            },
        )
    if package not in _warned:
        _warned.add(package)
        logger.warning(
            "A page uses current_engine, which only works while creatures run in "
            "the server; ui.node also works when they run in a process of their own",
            package=package,
        )
    return service.engine


def package_node(
    conn: HTTPConnection, service: TerrariumService = Depends(current_service)
) -> PackageNode:
    """The caller's way to the functions of this package's ``ui.node`` module."""
    return PackageNode(
        package_name(conn), service, partial(live_services, conn.app.state)
    )


def studio(service: TerrariumService = Depends(get_service)) -> "Studio":
    """A :class:`Studio` facade bound to this request's service."""
    return _studio(service=service)


__all__ = [
    "EXT_PACKAGE_SCOPE_KEY",
    "OwnerArgumentError",
    "OwnerForbiddenError",
    "PackageNode",
    "UICallContext",
    "caller_is_admin",
    "current_engine",
    "current_service",
    "current_user",
    "package_name",
    "package_node",
    "require_admin",
    "require_user",
    "studio",
    "LocalTerrariumService",
]
