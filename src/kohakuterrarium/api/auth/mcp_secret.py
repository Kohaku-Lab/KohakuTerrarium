"""The secret of the standalone MCP transport, given in the URL or in a header."""

import re
import secrets

from starlette.responses import PlainTextResponse

from kohakuterrarium.mcp_server.records import SECRET_HEADER

_HEADER = SECRET_HEADER.lower().encode("ascii")


class MCPSecretPath:
    """Gate all HTTP methods and hide the secret from downstream logging.

    A request names it as ``/mcp/<secret>``, or at ``/mcp`` in the header
    ``SECRET_HEADER``, for a client that writes its URLs into logs.
    """

    def __init__(self, app, *, secret: str):
        if not re.fullmatch(r"[A-Za-z0-9_-]{43,128}", secret):
            raise ValueError("MCP secret must be a high-entropy URL-safe token")
        self.app = app
        self.path = ("/mcp/" + secret).encode("ascii")
        self.secret = secret.encode("ascii")

    def _allowed(self, scope) -> bool:
        path = scope["path"].encode("utf-8")
        if path != b"/mcp":
            return secrets.compare_digest(path, self.path)
        given = [value for name, value in scope["headers"] if name == _HEADER]
        return len(given) == 1 and secrets.compare_digest(given[0], self.secret)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":
            await send({"type": "websocket.close", "code": 1008})
            return
        if not self._allowed(scope):
            await PlainTextResponse("Not Found", status_code=404)(scope, receive, send)
            return
        headers = [pair for pair in scope["headers"] if pair[0] != _HEADER]
        clean = dict(
            scope, path="/mcp", raw_path=b"/mcp", query_string=b"", headers=headers
        )
        await self.app(clean, receive, send)
