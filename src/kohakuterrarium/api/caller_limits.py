"""Tell the code behind a request that its caller's creatures are limited."""

from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api.auth.dependencies import USER_SCOPE_KEY
from kohakuterrarium.api.auth.host_paths import checked_paths
from kohakuterrarium.api.work_folders import WorkFolders
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.limited import acting_as
from kohakuterrarium.utils.limits import Limits


class CallerLimitsMiddleware:
    """Runs inside ``HostPathMiddleware``, which finds out who is limited."""

    def __init__(self, app: ASGIApp):
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        paths = checked_paths(scope)
        if paths is None or not paths.limited:
            await self._app(scope, receive, send)
            return
        user = scope[USER_SCOPE_KEY]
        work = WorkFolders(paths, user)

        def authority() -> CommandAuthority:
            return CommandAuthority(f"user:{user.id}", False, work.by_machine())

        with acting_as(authority, Limits(lambda: paths.scope)):
            await self._app(scope, receive, send)


__all__ = ["CallerLimitsMiddleware"]
