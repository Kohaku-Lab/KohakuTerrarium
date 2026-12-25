"""The web apps made of the ``ui.api`` of installed packages."""

import inspect
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, FastAPI
from fastapi.dependencies.models import Dependant
from starlette.types import ASGIApp

from kohakuterrarium.api.answers.errors import add_error_handlers
from kohakuterrarium.api.ext import current_engine
from kohakuterrarium.packages.slots.refs import import_package_ref
from kohakuterrarium.packages.slots.ui import UISlot
from kohakuterrarium.terrarium import LocalTerrariumService
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class PackageApp:
    """The app of one package, or why there is none."""

    app: ASGIApp | None = None
    error: str = ""
    uses_engine: bool = False


class PackageApps:
    """One app per package, made again when the package changes.

    ``state`` is the state of the apps; ``overrides`` replaces dependencies of them.
    """

    def __init__(
        self, state: Any, overrides: dict[Callable, Callable] | None = None
    ) -> None:
        self.state = state
        self._overrides = overrides or {}
        self._apps: dict[str, tuple[tuple, PackageApp]] = {}

    def get(self, slot: UISlot) -> PackageApp:
        if not slot.api:
            return PackageApp()
        cached = self._apps.get(slot.package)
        if cached is None or cached[0] != slot.fingerprint:
            made = self._build(slot, reload=cached is not None)
            cached = self._apps[slot.package] = (slot.fingerprint, made)
        return cached[1]

    def _build(self, slot: UISlot, *, reload: bool) -> PackageApp:
        try:
            target = import_package_ref(slot.package, slot.api, reload=reload)
        except Exception as e:
            logger.error(
                "Extension API failed to load",
                package=slot.package,
                api=slot.api,
                error=str(e),
                exc_info=True,
            )
            return PackageApp(error=f"{type(e).__name__}: {e}")
        if isinstance(target, APIRouter):
            app = FastAPI(title=f"{slot.package} extension")
            app.include_router(target)
        elif isinstance(target, FastAPI):
            app = target
        else:
            return PackageApp(error=f"{slot.api} is not an APIRouter or FastAPI app")
        app.state = self.state
        app.dependency_overrides.update(self._overrides)
        add_error_handlers(app)
        return PackageApp(app, uses_engine=_uses_engine(target.routes))


def _uses_engine(routes: Iterable[Any]) -> bool:
    """Whether one of ``routes`` asks for the engine or knows the service that has it."""
    return any(
        (
            _asks_for(route.dependant, current_engine) or _knows_engine(route.endpoint)
            if hasattr(route, "dependant")
            else _uses_engine(getattr(route, "routes", None) or ())
        )
        for route in routes
    )


def _knows_engine(endpoint: Callable[..., Any]) -> bool:
    """Whether the module of ``endpoint`` imports ``LocalTerrariumService``."""
    names = getattr(inspect.unwrap(endpoint), "__globals__", {})
    return any(value is LocalTerrariumService for value in names.values())


def _asks_for(dependant: Dependant, wanted: Callable[..., Any]) -> bool:
    return dependant.call is wanted or any(
        _asks_for(one, wanted) for one in dependant.dependencies
    )


__all__ = ["PackageApp", "PackageApps"]
