"""Names and ids with a slash in the address of a request.

``%2F`` within a name is a plain slash in the path that routes are matched with. A request
that has one is matched part by part, as its address was sent.
"""

import re
from collections.abc import Sequence
from urllib.parse import unquote

from starlette.convertors import PathConvertor, StringConvertor, register_url_convertor
from starlette.routing import BaseRoute, Match, Mount
from starlette.types import ASGIApp, Receive, Scope, Send

_API = ("/api/", "/ws/")
# Stands for a slash within one part while routes are matched. In an address that was sent
# it is no slash, but a sign that nothing has in its name.
_SLASH, _UNKNOWN = "\ufdd0", "\ufffd"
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
    name = unquote(part).replace(_SLASH, _UNKNOWN)
    return name if _LEADS_OUT.search(name) else name.replace("/", _SLASH)


def path_for_routes(scope: Scope, routes: Sequence[BaseRoute]) -> str:
    """The path with which ``routes`` are asked for a request: its parts as they were sent
    when one of ``routes`` takes it so, else its decoded path."""
    path = scope["path"].replace(_SLASH, _UNKNOWN)
    raw = scope.get("raw_path") or b""
    if b"%2f" not in raw.lower() or not path.startswith(_API):
        return path
    sent = raw.partition(b"?")[0].decode("latin-1")
    whole = "/".join(map(_whole, sent.split("/")))
    if unquote(sent) != scope["path"] or not whole.startswith(_API):
        return path
    asked = {**scope, "path": whole}
    taken = next((one for one in routes if one.matches(asked)[0] is Match.FULL), None)
    # What is mounted reads the path by itself.
    return path if taken is None or isinstance(taken, Mount) else whole


class WholeNamesMiddleware:
    """Match a request by its parts as they were sent when a name in it holds a slash.

    It is the innermost one: every other sees the path as it always was.
    """

    def __init__(self, app: ASGIApp, routes: Sequence[BaseRoute]) -> None:
        self._app = app
        self._routes = routes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            path = path_for_routes(scope, self._routes)
            scope = scope if path == scope["path"] else {**scope, "path": path}
        await self._app(scope, receive, send)


__all__ = ["WholeNamesMiddleware", "path_for_routes"]
