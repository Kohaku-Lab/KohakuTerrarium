"""The routes of an app, also where FastAPI includes a router lazily."""

import pytest
from fastapi.routing import APIRoute

try:  # FastAPI >= 0.116 — lazy include wrappers
    from fastapi.routing import _IncludedRouter
except ImportError:  # older FastAPI — routes are already flat
    _IncludedRouter = None


def _iter_api_routes(app):
    """``[(path as served, route), ...]`` for every API route."""
    out: list[tuple[str, APIRoute]] = []

    def walk(routes, prefix: str) -> None:
        for r in routes:
            if _IncludedRouter is not None and isinstance(r, _IncludedRouter):
                ctx = r.include_context
                sub = getattr(r, "original_router", None) or ctx.included_router
                walk(sub.routes, prefix + (getattr(ctx, "prefix", "") or ""))
            elif isinstance(r, APIRoute):
                out.append((prefix + r.path, r))

    walk(app.routes, "")
    return out


@pytest.fixture
def iter_api_routes():
    """Callable fixture: ``iter_api_routes(app) -> [(path, APIRoute), ...]``."""
    return _iter_api_routes
