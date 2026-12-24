"""The routes of the sign-in at one address."""

from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from mcp.server.auth.provider import construct_redirect_uri
from mcp.server.auth.routes import (
    AUTHORIZATION_PATH,
    REGISTRATION_PATH,
    build_metadata,
    cors_middleware,
    create_auth_routes,
)
from mcp.server.auth.routes import TOKEN_PATH as TOKEN_ROUTE
from mcp.server.auth.settings import ClientRegistrationOptions, RevocationOptions
from pydantic import AnyHttpUrl
from starlette.applications import Starlette
from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from kohakuterrarium.api.remote_access.agents import paths
from kohakuterrarium.api.remote_access.agents.signin.provider import SignIn
from kohakuterrarium.api.remote_access.pairing.body import (
    read_at_most,
    read_small_json,
)
from kohakuterrarium.api.remote_access.static_page import read_page

_PAGE, _PAGE_HEADERS = read_page(Path(__file__).with_name("page.html"))
_PRIVATE = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
}
# A program describes itself in far less.
_MAX_BODY = 16 * 1024
# Where each step of the package's routes is found here.
_PLACES = {
    AUTHORIZATION_PATH: paths.START_PAGE,
    TOKEN_ROUTE: paths.TOKEN_PATH,
    REGISTRATION_PATH: paths.REGISTER_PATH,
}


class _NamesIssuer:
    """Adds who answers to an error that goes back to a program (RFC 9207)."""

    def __init__(self, app: ASGIApp, issuer: str) -> None:
        self._app = app
        self._issuer = issuer

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def named(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [(k, self._name(k, v)) for k, v in message["headers"]]
                message = {**message, "headers": headers}
            await send(message)

        await self._app(scope, receive, named)

    def _name(self, header: bytes, value: bytes) -> bytes:
        if header.lower() != b"location":
            return value
        url = value.decode("latin-1")
        query = parse_qs(urlsplit(url).query)
        if "error" not in query or "iss" in query:
            return value
        return construct_redirect_uri(url, iss=self._issuer).encode("latin-1")


class _ShortBodies:
    """Hands a request on with its whole body, when that is as short as it has to be."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            body = await read_at_most(Request(scope, receive), _MAX_BODY)
        except ClientDisconnect:
            return
        if body is None:
            await JSONResponse({"error": "invalid_request"}, 413)(scope, receive, send)
            return
        messages = [{"type": "http.request", "body": body, "more_body": False}]

        async def read_again() -> Message:
            return messages.pop() if messages else await receive()

        await self._app(scope, read_again, send)


def _facts(content: dict) -> ASGIApp:
    async def tell(_: Request) -> Response:
        return JSONResponse(content, headers={"Cache-Control": "no-store"})

    return cors_middleware(tell, ["GET", "OPTIONS"])


async def _page(_: Request) -> Response:
    return Response(_PAGE, headers={**_PAGE_HEADERS, **_PRIVATE})


async def _not_readable(_: Request, exc: Exception) -> Response:
    return JSONResponse({"error": "invalid_request"}, 400)


def sign_in_app(sign_in: SignIn) -> ASGIApp:
    """Everything a program and a browser ask for while an agent signs in."""
    issuer = AnyHttpUrl(sign_in.issuer)
    registers = ClientRegistrationOptions(enabled=True)
    metadata = build_metadata(issuer, None, registers, RevocationOptions())
    server = {
        **metadata.model_dump(mode="json", exclude_none=True),
        "issuer": sign_in.issuer,
        "authorization_endpoint": sign_in.origin + paths.START_PAGE,
        "token_endpoint_auth_methods_supported": [
            "none",
            "client_secret_post",
            "client_secret_basic",
        ],
        "client_id_metadata_document_supported": True,
        "authorization_response_iss_parameter_supported": True,
    }
    resource = {
        "resource": sign_in.origin + paths.MCP_PATH,
        "authorization_servers": [sign_in.issuer],
        "bearer_methods_supported": ["header"],
        "resource_name": "KohakuTerrarium",
    }

    async def wait(request: Request) -> Response:
        body = await read_small_json(request)
        return JSONResponse(sign_in.look(str(body.get("ticket", ""))), headers=_PRIVATE)

    routes = [
        Route(place, _facts(content), methods=["GET", "OPTIONS"])
        for place, content in (
            (paths.SERVER_FACTS + paths.ISSUER, server),
            (paths.SERVER_FACTS, server),
            (paths.RESOURCE_FACTS + paths.MCP_PATH, resource),
            (paths.RESOURCE_FACTS, resource),
        )
    ]
    for route in create_auth_routes(
        sign_in, issuer, client_registration_options=registers
    ):
        if (place := _PLACES.get(route.path)) is None:
            continue
        endpoint = route.endpoint
        if place == paths.START_PAGE:
            endpoint = _NamesIssuer(endpoint, sign_in.issuer)
        routes.append(Route(place, endpoint, methods=list(route.methods)))
    routes += [
        Route(paths.ALLOW_PAGE, _page, methods=["GET"]),
        Route(paths.WAIT_STEP, wait, methods=["POST"]),
    ]
    handlers = {ValueError: _not_readable}
    return _ShortBodies(Starlette(routes=routes, exception_handlers=handlers))


__all__ = ["sign_in_app"]
