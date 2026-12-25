"""The pictures of the working folder that the text of a Pearl shows."""

import json
import re
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any
from urllib.parse import unquote

_NAMED = re.compile(
    r"[\"'(=]\s*([^\"'()<>\n]+?\.(?:png|jpe?g|gif|webp|svg|avif|bmp))(?=[\"')\s>])",
    re.IGNORECASE,
)
_ELSEWHERE = re.compile(r"//|/api/|[a-z][a-z0-9+.-]+:", re.IGNORECASE)


def pictures_named(text: str, data: Any = None) -> list[str]:
    """The paths of pictures that a page or document names, as it names them."""
    if data is not None:
        text += json.dumps(data, ensure_ascii=False, default=str)
    names = dict.fromkeys(found[1].strip() for found in _NAMED.finditer(text))
    return [name for name in names if not _ELSEWHERE.match(name)]


def place_within(name: str) -> PurePosixPath | None:
    """Where a picture lies below its folder; ``None`` for one that lies outside."""
    path = unquote(name)
    if PureWindowsPath(path).drive or path.startswith(("/", "\\", "~")):
        return None
    parts = [part for part in re.split(r"[\\/]+", path) if part not in ("", ".")]
    return None if not parts or ".." in parts else PurePosixPath(*parts)


__all__ = ["pictures_named", "place_within"]
