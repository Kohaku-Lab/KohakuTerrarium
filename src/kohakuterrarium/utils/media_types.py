"""The media type of a file by its name, the same on every machine.

``mimetypes.guess_type`` also reads the Windows registry and ``/etc/mime.types``,
where other programs put their own types; nothing here does.
"""

import mimetypes
from functools import lru_cache
from pathlib import PurePath

UNKNOWN = "application/octet-stream"

_TYPES = {
    ".html": "text/html",
    ".htm": "text/html",
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".json": "application/json",
    ".map": "application/json",
    ".wasm": "application/wasm",
    ".webmanifest": "application/manifest+json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".avif": "image/avif",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".ttf": "font/ttf",
    ".otf": "font/otf",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".csv": "text/csv",
    ".yaml": "application/yaml",
    ".yml": "application/yaml",
    ".toml": "application/toml",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".opus": "audio/opus",
    ".aac": "audio/aac",
    ".amr": "audio/amr",
    ".aiff": "audio/aiff",
    ".wma": "audio/x-ms-wma",
    ".weba": "audio/webm",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".mkv": "video/matroska",
    ".mov": "video/quicktime",
    ".m4v": "video/x-m4v",
    ".wmv": "video/x-ms-wmv",
    ".zip": "application/zip",
    ".gz": "application/gzip",
    ".tgz": "application/gzip",
    ".bz2": "application/x-bzip2",
    ".xz": "application/x-xz",
    ".zst": "application/zstd",
    ".7z": "application/x-7z-compressed",
}


@lru_cache(maxsize=1)
def _all_types() -> dict[str, str]:
    """The table above over the one that Python ships."""
    return {**mimetypes.MimeTypes().types_map[True], **_TYPES}


def media_type(name: str | PurePath, unknown: str = UNKNOWN) -> str:
    """The type of the file called ``name``, or ``unknown``."""
    return _all_types().get(PurePath(name).suffix.lower(), unknown)


def ending(kind: str, unknown: str = ".bin") -> str:
    """The ending for a file of the type ``kind``, or ``unknown``."""
    kind = kind.partition(";")[0].strip().lower()
    known = (
        end for table in (_TYPES, _all_types()) for end in table if table[end] == kind
    )
    return next(known, unknown)


__all__ = ["UNKNOWN", "ending", "media_type"]
