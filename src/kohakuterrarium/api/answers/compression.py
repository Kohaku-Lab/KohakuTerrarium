"""Gzip for the JSON answers of the API."""

import gzip

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.answers.static_assets import accepts_encoding

MIN_BYTES = 1024
# Bodies above this are compressed off the event loop.
OFF_LOOP_BYTES = 32 * 1024
COMPRESS_LEVEL = 3
# Answers with passwords or tokens: a compressed length tells about its content.
PLAIN_PREFIXES = ("/api/auth/", "/api/lab/")


class JsonCompressionMiddleware:
    """Gzips a JSON body that is sent in one piece to a client that accepts it.

    Streams, files, socket traffic and short answers pass through unchanged, and so
    does a body that is promised byte for byte (a strong ``ETag``).
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"].startswith(PLAIN_PREFIXES):
            await self.app(scope, receive, send)
            return
        accept = Headers(scope=scope).get("accept-encoding", "")
        accepted = accepts_encoding(accept, "gzip")
        start: Message | None = None

        async def send_compressed(message: Message) -> None:
            nonlocal start
            if message["type"] == "http.response.start" and _is_json(message):
                start = message
                return
            if start is None:
                await send(message)
                return
            head, start = start, None
            body = message.get("body", b"")
            if not message.get("more_body") and len(body) >= MIN_BYTES:
                headers = MutableHeaders(scope=head)
                headers.add_vary_header("Accept-Encoding")
                if accepted:
                    body = await _gzip(body)
                    headers["Content-Encoding"] = "gzip"
                    headers["Content-Length"] = str(len(body))
                    message = {**message, "body": body}
            await send(head)
            await send(message)

        await self.app(scope, receive, send_compressed)


def _is_json(start: Message) -> bool:
    """Whether a response start announces a whole, plain JSON body."""
    headers = Headers(raw=start["headers"])
    kind = headers.get("content-type", "").partition(";")[0].strip().lower()
    return (
        kind == "application/json"
        and "content-encoding" not in headers
        and "content-range" not in headers
        and headers.get("etag", "W/").startswith("W/")
    )


async def _gzip(body: bytes) -> bytes:
    if len(body) < OFF_LOOP_BYTES:
        return _compress(body)
    return await run_in_io_executor(_compress, body)


def _compress(body: bytes) -> bytes:
    return gzip.compress(body, COMPRESS_LEVEL, mtime=0)
