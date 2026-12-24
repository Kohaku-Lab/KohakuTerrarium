"""Routes that FastAPI reads when they are first used.

FastAPI works out the parameters of a route when it is declared and again where its
router is included: most of the start of a server with several hundred routes.
"""

import threading
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute
from starlette.routing import compile_path
from starlette.types import Lifespan

_reading = threading.RLock()


class LateRoute(APIRoute):
    """An :class:`APIRoute` that knows its address, and the rest once somebody asks."""

    def __init__(self, path: str, endpoint: Callable[..., Any], **given: Any) -> None:
        self.path = path
        self.endpoint = endpoint
        self.given = given
        self.path_regex, self.path_format, self.param_convertors = compile_path(path)
        self._unread = True

    def __getattr__(self, name: str) -> Any:
        with _reading:
            known = self.__dict__
            if known.get("_unread"):
                self._unread = False
                try:
                    super().__init__(self.path, self.endpoint, **self.given)
                except BaseException:
                    self._unread = True
                    raise
            if name in known:
                return known[name]
        raise AttributeError(name)

    def under(self, prefix: str, **more: Any) -> "LateRoute":
        """The same route below ``prefix``; lists in ``more`` go before its own."""
        given = dict(self.given)
        for key, value in more.items():
            own = given.get(key)
            given[key] = [*value, *(own or [])] if isinstance(value, list) else value
        return type(self)(prefix + self.path, self.endpoint, **given)


def _include(
    target: APIRouter,
    include: Callable[..., None],
    router: APIRouter,
    prefix: str,
    **options: Any,
) -> None:
    """Give ``target`` the routes of ``router``; FastAPI includes what is no late route."""
    late = [route for route in router.routes if isinstance(route, LateRoute)]
    if set(options) - {"tags", "include_in_schema"} or len(late) < len(router.routes):
        include(router, prefix=prefix, **options)
        return
    tags = list(options.get("tags") or [])
    more: dict[str, Any] = {"tags": [*target.tags, *tags]}
    if target.dependencies:
        more["dependencies"] = list(target.dependencies)
    if not options.get("include_in_schema", True):
        more["include_in_schema"] = False
    provider = target.dependency_overrides_provider
    if provider is not None:
        more["dependency_overrides_provider"] = provider
    target.routes.extend(route.under(target.prefix + prefix, **more) for route in late)


class Router(APIRouter):
    """An ``APIRouter`` of :class:`LateRoute`; every module of ``api`` declares one."""

    def __init__(self, **options: Any) -> None:
        super().__init__(**{"route_class": LateRoute, **options})

    def include_router(
        self, router: APIRouter, *, prefix: str = "", **options: Any
    ) -> None:
        _include(self, super().include_router, router, prefix, **options)


class Api(FastAPI):
    """A ``FastAPI`` whose routes from a :class:`Router` stay unread until used.

    ``lifespan`` is all that happens at its start and end: FastAPI would read every
    route to look for ``Depends(scope="lifespan")``, which has no effect here.
    """

    def __init__(self, *, lifespan: Lifespan, **options: Any) -> None:
        super().__init__(lifespan=lifespan, **options)
        self.router.lifespan_context = lifespan

    def include_router(
        self, router: APIRouter, *, prefix: str = "", **options: Any
    ) -> None:
        _include(self.router, super().include_router, router, prefix, **options)


__all__ = ["Api", "LateRoute", "Router"]
