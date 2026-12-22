"""Static files for the web frontend's hashed build output."""

import asyncio
import gzip
import os
from pathlib import Path

from starlette.datastructures import Headers
from starlette.responses import FileResponse, Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

COMPRESSIBLE_SUFFIXES = frozenset(
    {".css", ".html", ".js", ".json", ".map", ".mjs", ".svg", ".txt", ".ttf", ".wasm"}
)
MIN_COMPRESS_BYTES = 1024
COMPRESS_LEVEL = 6
IMMUTABLE = "public, max-age=31536000, immutable"


def accepts_gzip(header: str) -> bool:
    """Whether an ``Accept-Encoding`` header value allows a gzip body."""
    allowed: dict[str, bool] = {}
    for item in header.lower().split(","):
        coding, _, params = item.partition(";")
        weight = params.replace(" ", "").removeprefix("q=") or "1"
        try:
            allowed[coding.strip()] = float(weight) > 0
        except ValueError:
            allowed[coding.strip()] = False
    return allowed.get("gzip", allowed.get("*", False))


class HashedAssets(StaticFiles):
    """Serves files whose names carry a content hash.

    Text files are gzipped for clients that accept it and kept compressed in
    memory; every file may be cached by the browser for good, because changed
    content has another name.
    """

    def __init__(self, *, directory: str | Path) -> None:
        super().__init__(directory=str(directory))
        self._gzipped: dict[str, tuple[int, int, bytes]] = {}

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        if response.status_code not in (200, 206, 304):
            return response
        response.headers["Cache-Control"] = IMMUTABLE
        if Path(path).suffix.lower() not in COMPRESSIBLE_SUFFIXES:
            return response
        response.headers.add_vary_header("Accept-Encoding")
        request = Headers(scope=scope)
        if (
            not isinstance(response, FileResponse)
            or scope["method"] != "GET"
            or "range" in request
            or not accepts_gzip(request.get("accept-encoding", ""))
        ):
            return response
        stat = response.stat_result or await asyncio.to_thread(os.stat, response.path)
        if stat.st_size < MIN_COMPRESS_BYTES:
            return response
        body = await self._gzip(str(response.path), stat)
        headers = {
            key: value
            for key, value in response.headers.items()
            if key not in ("content-length", "accept-ranges", "etag")
        }
        headers["Content-Encoding"] = "gzip"
        # Weak: the same content in another encoding than the file on disk.
        headers["ETag"] = f'W/{response.headers["etag"]}'
        return Response(body, headers=headers)

    async def _gzip(self, file: str, stat: os.stat_result) -> bytes:
        """The gzipped content of ``file``, compressed once per version of it."""
        cached = self._gzipped.get(file)
        if cached and cached[:2] == (stat.st_mtime_ns, stat.st_size):
            return cached[2]
        body = await asyncio.to_thread(_gzip_file, file)
        self._gzipped[file] = (stat.st_mtime_ns, stat.st_size, body)
        return body


def _gzip_file(file: str) -> bytes:
    return gzip.compress(Path(file).read_bytes(), COMPRESS_LEVEL, mtime=0)
