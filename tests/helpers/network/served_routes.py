"""Every route and socket an app serves, for tables that must not miss one."""

import re

from fastapi import FastAPI


def served_routes(app: FastAPI) -> list[tuple[str, str]]:
    """Every ``(method, path)`` the app serves; ``WS`` for sockets and mounts too."""
    found: set[tuple[str, str]] = set()

    def walk(routes, prefix):
        for route in routes:
            inner = getattr(route, "original_router", None)
            if inner is not None:
                walk(inner.routes, prefix + (route.include_context.prefix or ""))
                continue
            path = prefix + route.path
            methods = getattr(route, "methods", None)
            if hasattr(route, "app") and hasattr(route, "routes"):
                path, methods = path + "/package/anything", {"GET", "POST", "WS"}
            for method in methods or {"WS"}:
                found.add((method, re.sub(r"\{[^}]+\}", "x", path)))

    walk(app.routes, "")
    return sorted(found)
