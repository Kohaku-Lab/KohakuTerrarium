"""Tell the code behind a request that its caller's creatures are limited."""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.dependencies import USER_SCOPE_KEY
from kohakuterrarium.api.auth.host_paths import HostPaths, checked_paths, user_paths
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.auth.users import get_user_by_id
from kohakuterrarium.api.work_folders import WorkFolders
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.limited import acting_as
from kohakuterrarium.utils.limits import Limits


@contextmanager
def limits_of_account(paths: HostPaths | None, user: User | None) -> Iterator[None]:
    """Limit what is started inside as ``user`` is limited, if the account is."""
    if paths is None or not paths.limited or user is None:
        yield
        return
    work = WorkFolders(paths, user)

    def authority() -> CommandAuthority:
        return CommandAuthority(f"user:{user.id}", False, work.by_machine())

    with acting_as(authority, Limits(lambda: paths.scope)):
        yield


async def authority_of(app: Any, principal: str) -> CommandAuthority | None:
    """The rights an account has now, for its creatures; None for an unknown one."""
    return await asyncio.to_thread(_authority_of, app, principal)


def _authority_of(app: Any, principal: str) -> CommandAuthority | None:
    kind, _, number = principal.partition(":")
    if kind != "user" or not number.isdigit():
        return None
    with connection() as conn:
        user = get_user_by_id(conn, int(number))
    if user is None or not user.is_active:
        return None
    folders = WorkFolders(user_paths(app, user), user).by_machine()
    return CommandAuthority(principal, False, folders)


class CallerLimitsMiddleware:
    """Runs inside ``HostPathMiddleware``, which finds out who is limited."""

    def __init__(self, app: ASGIApp):
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        with limits_of_account(checked_paths(scope), scope.get(USER_SCOPE_KEY)):
            await self._app(scope, receive, send)


__all__ = ["CallerLimitsMiddleware", "limits_of_account"]
