"""Names and ids with a slash in the address of a request.

``%2F`` within a name is a plain slash in the path that routes are matched with. A request
that has one is matched part by part, as its address was sent.
"""

import re
from collections.abc import Sequence
from urllib.parse import unquote

from starlette.convertors import PathConvertor, StringConvertor, register_url_convertor
from starlette.routing import BaseRoute, Match
from starlette.types import ASGIApp, Receive, Scope, Send

# Stands for a slash within one part while routes are matched; no text has this sign.
_SLASH = "\ufdd0"
# What leads out of a folder when a route reads it as the name of a file.
_LEADS_OUT = re.compile(r"(?:^|[/\\])\.\.(?:[/\\]|$)|^[/\\]|^[A-Za-z]:")


class _Name(StringConvertor):
    """``{name}``: one part of the address, with the slashes it was sent with."""

    def convert(self, value: str) -> str:
        return value.replace(_SLASH, "/")


class _Path(PathConvertor):
    """``{name:path}``: the rest of the address."""

    def convert(self, value: str) -> str:
        return value.replace(_SLASH, "/")


register_url_convertor("str", _Name())
register_url_convertor("path", _Path())


def _whole(part: str) -> str:
    name = unquote(part)
    return name if _LEADS_OUT.search(name) else name.replace("/", _SLASH)


class WholeNamesMiddleware:
    """Match a request by its parts as they were sent when a name in it holds a slash.

    It is the innermost one: every other sees the path as it always was.
    """

    def __init__(self, app: ASGIApp, routes: Sequence[BaseRoute]) -> None:
        self._app = app
        self._routes = routes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        raw = scope.get("raw_path") or b""
        if b"%2f" in raw.lower() and scope["path"].startswith(("/api/", "/ws/")):
            parts = raw.partition(b"?")[0].decode("latin-1").split("/")
            whole = {**scope, "path": "/".join(map(_whole, parts))}
            if any(route.matches(whole)[0] is Match.FULL for route in self._routes):
                scope = whole
        await self._app(scope, receive, send)


__all__ = ["WholeNamesMiddleware"]
