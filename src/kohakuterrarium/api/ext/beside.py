"""Requests to the page of a package that run in the process of the creatures.

The server passes a request or socket on as a node stream; its frames are the ASGI
messages of both sides. :func:`page` answers it there with the app of the package.
"""

import asyncio
from collections.abc import Iterator
from dataclasses import asdict, replace
from typing import Any

from fastapi import Depends, HTTPException
from starlette.datastructures import State
from starlette.requests import HTTPConnection
from starlette.types import Message, Receive, Scope, Send

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.dependencies import (
    USER_SCOPE_KEY,
    get_auth_config,
    get_optional_user,
    holds_admin_token,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.ext import EXT_PACKAGE_SCOPE_KEY, package_name, package_node
from kohakuterrarium.api.ext.apps import PackageApps
from kohakuterrarium.api.ext.package_node import PackageNode
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.packages.slots.ui import get_package_ui
from kohakuterrarium.studio.node.sessions.here import stream_here
from kohakuterrarium.terrarium.service.node.registry import node_stream
from kohakuterrarium.terrarium.service.node.stream import NodePort, NodeStream
from kohakuterrarium.utils.async_utils import end_tasks

PAGE_STREAM = "package.page"

# What of an ASGI scope says something about the request itself.
_SCOPE_KEYS = (
    "type",
    "asgi",
    "http_version",
    "scheme",
    "method",
    "path",
    "raw_path",
    "root_path",
    "query_string",
    "headers",
    "client",
    "server",
    "subprotocols",
)
_BYTES_KEYS = ("raw_path", "query_string")
_SERVICE_SCOPE_KEY = "kt.ext.service"
# Stands for the admin token in the node, which never gets the real one.
_ADMIN = "given"
# The largest piece of an answer in one frame.
_PIECE = 64 * 1024
# How many frames a page is ahead of a slow browser at most.
_WINDOW = 64


async def pass_on(
    service: Any, conn: HTTPConnection, scope: Scope, receive: Receive, send: Send
) -> None:
    """Have the process of the creatures answer ``scope``; ``conn`` tells who asks."""
    user = get_optional_user(conn)
    config = get_auth_config(conn)
    stream = await stream_here(
        service,
        PAGE_STREAM,
        package=scope[EXT_PACKAGE_SCOPE_KEY],
        scope=_plain_scope(scope),
        user=asdict(user) if user is not None else None,
        config=asdict(
            replace(
                config,
                host_token="",
                admin_token=_ADMIN if config.admin_token_enabled else "",
            )
        ),
        is_admin=holds_admin_token(conn),
    )
    async with stream:
        incoming = asyncio.create_task(_forward(receive, stream))
        try:
            async for message in stream:
                await send(_as_asgi(message))
                await stream.taken()
        finally:
            await end_tasks(incoming)


async def _forward(receive: Receive, stream: NodeStream) -> None:
    while True:
        message = await receive()
        await stream.send(message)
        if message["type"].endswith(".disconnect"):
            return


def _plain_scope(scope: Scope) -> dict[str, Any]:
    plain = _as_plain({key: scope[key] for key in _SCOPE_KEYS if key in scope})
    for key in _BYTES_KEYS:
        if plain.get(key) is not None:
            plain[key] = plain[key].decode("latin-1")
    return plain


def _asgi_scope(plain: dict[str, Any]) -> Scope:
    scope = _as_asgi(plain)
    for key in _BYTES_KEYS:
        if scope.get(key) is not None:
            scope[key] = scope[key].encode("latin-1")
    return scope


def _as_plain(message: dict[str, Any]) -> dict[str, Any]:
    """``message`` with headers a link can carry."""
    if "headers" not in message:
        return message
    pairs = [[k.decode("latin-1"), v.decode("latin-1")] for k, v in message["headers"]]
    return {**message, "headers": pairs}


def _as_asgi(message: dict[str, Any]) -> dict[str, Any]:
    if "headers" not in message:
        return message
    pairs = [(k.encode("latin-1"), v.encode("latin-1")) for k, v in message["headers"]]
    return {**message, "headers": pairs}


def _pieces(message: Message) -> Iterator[Message]:
    body = message.get("body", b"")
    if message["type"] != "http.response.body" or len(body) <= _PIECE:
        yield message
        return
    for start in range(0, len(body), _PIECE):
        more = start + _PIECE < len(body) or message.get("more_body", False)
        yield {**message, "body": body[start : start + _PIECE], "more_body": more}


def _service_of_request(conn: HTTPConnection) -> Any:
    return conn.scope[_SERVICE_SCOPE_KEY]


def _package_node(
    conn: HTTPConnection, service: Any = Depends(get_service)
) -> PackageNode:
    def everyone() -> list[Any]:
        if get_auth_config(conn).multi_user_enabled:
            raise HTTPException(
                status_code=501,
                detail={
                    "error": "accounts_elsewhere",
                    "message": (
                        "This page cannot ask the creatures of all accounts, because "
                        "it runs beside those of one. For its author: move what uses "
                        "current_engine to the module that ui.node names."
                    ),
                },
            )
        return [service]

    return PackageNode(package_name(conn), service, everyone)


_apps = PackageApps(
    State(), {get_service: _service_of_request, package_node: _package_node}
)


@node_stream(PAGE_STREAM)
async def page(
    service: Any,
    port: NodePort,
    *,
    package: str,
    scope: dict[str, Any],
    user: dict[str, Any] | None,
    config: dict[str, Any],
    is_admin: bool,
) -> None:
    """Answer one request or socket with the ``ui.api`` of ``package``."""
    slot = get_package_ui(package)
    made = _apps.get(slot) if slot is not None else None
    if made is None or made.app is None:
        why = made.error if made is not None else "it is not installed"
        raise NotFoundError(f"The page of {package} cannot be opened: {why}")
    _apps.state.auth_config = AuthConfig(**config)
    scope = _asgi_scope(scope)
    scope["headers"] = [h for h in scope["headers"] if h[0] != b"x-admin-token"]
    if is_admin:
        scope["headers"].append((b"x-admin-token", _ADMIN.encode()))
    scope[EXT_PACKAGE_SCOPE_KEY] = package
    scope[_SERVICE_SCOPE_KEY] = service
    scope[USER_SCOPE_KEY] = (
        User(**{**user, "folders": tuple(user["folders"])}) if user else None
    )

    async def send(message: Message) -> None:
        for piece in _pieces(message):
            await port.send(_as_plain(piece))

    port.ready(window=_WINDOW)
    await made.app(scope, port.receive, send)


__all__ = ["PAGE_STREAM", "pass_on"]
