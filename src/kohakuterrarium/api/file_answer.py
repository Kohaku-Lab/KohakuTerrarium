"""Answer a request with the bytes of a file, of this server or another machine."""

from fastapi import Response
from fastapi.responses import FileResponse, StreamingResponse

from kohakuterrarium.api.content_headers import untrusted_content_headers
from kohakuterrarium.studio.attach.workspace.source import FileSource


def file_answer(source: FileSource) -> Response:
    """The bytes of ``source`` as they are read."""
    headers = untrusted_content_headers(source.media_type)
    if source.path is not None:
        return FileResponse(source.path, media_type=source.media_type, headers=headers)
    headers["Content-Length"] = str(source.size)
    return StreamingResponse(
        source.parts, media_type=source.media_type, headers=headers
    )


__all__ = ["file_answer"]
