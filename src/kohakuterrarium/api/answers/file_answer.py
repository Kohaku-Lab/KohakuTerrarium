"""Answer a request with the bytes of a file, of this server or another machine."""

import os
import re
from collections.abc import Mapping
from email.utils import formatdate
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from fastapi import Response
from fastapi.responses import FileResponse, StreamingResponse
from starlette.types import Receive, Scope, Send

from kohakuterrarium.api.answers.content_headers import untrusted_content_headers
from kohakuterrarium.studio.attach.workspace.source import FileSource
from kohakuterrarium.utils.file.look import file_tag

if TYPE_CHECKING:
    from kohakuterrarium.studio.persistence.files.raw import RawFile

_ONE_RANGE = re.compile(r"bytes=\s*(\d*)\s*-\s*(\d*)\s*$")


def file_answer(source: FileSource, asked: Mapping[str, str]) -> Response:
    """The bytes of ``source`` as they are read, or the part the headers ``asked`` for."""
    headers = untrusted_content_headers(source.media_type)
    if source.path is not None:
        return _Whole(source.path, media_type=source.media_type, headers=headers)
    size, status = source.size, 200
    headers["Accept-Ranges"] = "bytes"
    headers["ETag"] = tag = f'"{file_tag(source.modified, size)}"'
    headers["Last-Modified"] = changed = formatdate(source.modified / 1e9, usegmt=True)
    start, end = 0, size
    wanted = asked.get("range")
    part = _part_of(wanted, size) if wanted else None
    if part and asked.get("if-range", tag) in (tag, changed):
        start, end = part
        if start >= size or not end:
            return Response(
                status_code=416, headers={"Content-Range": f"bytes */{size}"}
            )
        status = 206
        headers["Content-Range"] = f"bytes {start}-{end - 1}/{size}"
    headers["Content-Length"] = str(end - start)
    return _Pieces(
        source.read(start, end),
        status_code=status,
        media_type=source.media_type,
        headers=headers,
    )


def _part_of(wanted: str, size: int) -> tuple[int, int] | None:
    """Start and end of the ``wanted`` bytes, as far as a file of ``size`` has them.

    ``None`` for several parts at once and for what is no range: the whole file is
    the answer.
    """
    found = _ONE_RANGE.match(wanted)
    first, last = found.groups() if found else ("", "")
    if first and (not last or int(first) <= int(last)):
        return int(first), min(int(last) + 1, size) if last else size
    if last and not first:
        return max(0, size - int(last)) if int(last) else size, size
    return None


def attachment(name: str) -> str:
    """The ``Content-Disposition`` of a file to be saved as ``name``."""
    return f"attachment; filename*=UTF-8''{quote(name)}"


def raw_file_answer(raw: "RawFile") -> Response:
    """The file of a session, to be saved by the browser."""
    kind = "application/octet-stream"
    headers = untrusted_content_headers(kind)
    headers["Content-Disposition"] = attachment(raw.name)
    if raw.size is not None:
        headers["Content-Length"] = str(raw.size)
    return _Raw(raw, media_type=kind, headers=headers)


class _Whole(FileResponse):
    """A file of this computer, with the ``ETag`` that it has when read from elsewhere."""

    def set_stat_headers(self, stat_result: os.stat_result) -> None:
        tag = file_tag(stat_result.st_mtime_ns, stat_result.st_size)
        self.headers.setdefault("etag", f'"{tag}"')
        super().set_stat_headers(stat_result)


class _Pieces(StreamingResponse):
    """Asks for no more pieces once the client has left."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            await self.body_iterator.aclose()


class _Raw(_Pieces):
    """Ends the file once it was sent or the client has left."""

    def __init__(self, raw: "RawFile", **options: Any) -> None:
        super().__init__(raw.pieces, **options)
        self._raw = raw

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._raw.close()


__all__ = ["attachment", "file_answer", "raw_file_answer"]
