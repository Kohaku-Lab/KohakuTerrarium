"""Static files for the web frontend's hashed build output."""

import asyncio
import gzip
import os
from pathlib import Path

from starlette.datastructures import Headers
from starlette.responses import FileResponse, Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from kohakuterrarium.utils.media_types import media_type

COMPRESSIBLE_SUFFIXES = frozenset(
    {".css", ".html", ".js", ".json", ".map", ".mjs", ".svg", ".txt", ".ttf", ".wasm"}
)
MIN_COMPRESS_BYTES = 1024
BROTLI_SUFFIX = ".br"
COMPRESS_LEVEL = 6
IMMUTABLE = "public, max-age=31536000, immutable"


def accepts_encoding(header: str, coding: str) -> bool:
    """Whether an ``Accept-Encoding`` header value allows a body in ``coding``."""
    allowed: dict[str, bool] = {}
    for item in header.lower().split(","):
        name, _, params = item.partition(";")
        weight = params.replace(" ", "").removeprefix("q=") or "1"
        try:
            allowed[name.strip()] = float(weight) > 0
        except ValueError:
            allowed[name.strip()] = False
    return allowed.get(coding, allowed.get("*", False))


class HashedAssets(StaticFiles):
    """Serves files whose names carry a content hash.

    A text file goes out as its Brotli copy, ``<name>.br`` beside it, which the
    frontend build writes, or gzipped and then kept compressed in memory, as the
    client accepts. Every file may be cached by the browser for good, because
    changed content has another name.
    """

    def __init__(self, *, directory: str | Path) -> None:
        super().__init__(directory=str(directory))
        self._gzipped: dict[str, tuple[int, int, bytes]] = {}

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        if response.status_code not in (200, 206, 304):
            return response
        response.headers["Cache-Control"] = IMMUTABLE
        if isinstance(response, FileResponse):
            response.headers["Content-Type"] = _content_type(path)
        if Path(path).suffix.lower() not in COMPRESSIBLE_SUFFIXES:
            return response
        response.headers.add_vary_header("Accept-Encoding")
        request = Headers(scope=scope)
        if (
            not isinstance(response, FileResponse)
            or scope["method"] != "GET"
            or "range" in request
        ):
            return response
        accept = request.get("accept-encoding", "")
        if accepts_encoding(accept, "br"):
            packed = Path(f"{response.path}{BROTLI_SUFFIX}")
            if await asyncio.to_thread(packed.is_file):
                body = await asyncio.to_thread(packed.read_bytes)
                return Response(body, headers=_encoded_headers(response, "br"))
        if not accepts_encoding(accept, "gzip"):
            return response
        stat = response.stat_result or await asyncio.to_thread(os.stat, response.path)
        if stat.st_size < MIN_COMPRESS_BYTES:
            return response
        body = await self._gzip(str(response.path), stat)
        return Response(body, headers=_encoded_headers(response, "gzip"))

    async def _gzip(self, file: str, stat: os.stat_result) -> bytes:
        """The gzipped content of ``file``, compressed once per version of it."""
        cached = self._gzipped.get(file)
        if cached and cached[:2] == (stat.st_mtime_ns, stat.st_size):
            return cached[2]
        body = await asyncio.to_thread(_gzip_file, file)
        self._gzipped[file] = (stat.st_mtime_ns, stat.st_size, body)
        return body


def _content_type(path: str) -> str:
    kind = media_type(path)
    return f"{kind}; charset=utf-8" if kind.startswith("text/") else kind


def _encoded_headers(plain: Response, coding: str) -> dict[str, str]:
    """Headers of ``plain`` for the same content sent in ``coding``."""
    headers = {
        key: value
        for key, value in plain.headers.items()
        if key not in ("content-length", "accept-ranges", "etag")
    }
    headers["content-encoding"] = coding
    # Weak: the same content in another encoding than the file on disk.
    headers["etag"] = f'W/{plain.headers["etag"]}'
    return headers


def _gzip_file(file: str) -> bytes:
    return gzip.compress(Path(file).read_bytes(), COMPRESS_LEVEL, mtime=0)
