"""Tell the code behind a request that its caller's creatures are limited."""

from collections.abc import Iterator
from contextlib import contextmanager

from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.dependencies import USER_SCOPE_KEY
from kohakuterrarium.api.auth.host_paths import HostPaths, checked_paths
from kohakuterrarium.api.caller.work_folders import WorkFolders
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
        return CommandAuthority(f"user:{user.id}", True, work.by_machine())

    with acting_as(authority, Limits(lambda: paths.scope)):
        yield


class CallerLimitsMiddleware:
    """Runs inside ``HostPathMiddleware``, which finds out who is limited."""

    def __init__(self, app: ASGIApp):
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        with limits_of_account(checked_paths(scope), scope.get(USER_SCOPE_KEY)):
            await self._app(scope, receive, send)


__all__ = ["CallerLimitsMiddleware", "limits_of_account"]
