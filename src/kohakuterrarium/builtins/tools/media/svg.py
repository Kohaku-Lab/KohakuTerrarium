"""SVG drawings: checked, drawn as a picture, and with the local pictures they show inside."""

import re
from collections.abc import Callable
from html import unescape
from urllib.parse import unquote
from xml.etree import ElementTree

from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.logging import get_logger

pymupdf = deferred_module("pymupdf")

logger = get_logger(__name__)

# The longer side of a drawing made for a model to look at.
DRAWN_SIDE = 1024
_HREF = re.compile(
    r"""(<(?:\w+:)?image\b[^>]*?\s(?:xlink:)?href\s*=\s*)(["'])(.*?)\2""", re.S
)
_INSIDE = re.compile(r"data:image/[^\"']{200,}")
_NOT_LOCAL = re.compile(r"^(?:[a-z][a-z0-9+.-]+:|#|//)", re.I)


def check_svg(data: bytes) -> None:
    """Raise ``ValueError`` unless ``data`` is an SVG document."""
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError as exc:
        raise ValueError(f"not a readable SVG: {exc}") from exc
    if root.tag.rpartition("}")[2] != "svg":
        raise ValueError("not an SVG: its outermost element is not <svg>")
    if not root.tag.startswith("{"):
        raise ValueError(
            'the <svg> element needs xmlns="http://www.w3.org/2000/svg" to be shown'
        )


def draw_svg(data: bytes) -> bytes | None:
    """The drawing as PNG, ``None`` where it cannot be drawn (requires blocking)."""
    try:
        with pymupdf.open(stream=data, filetype="svg") as document:
            page = document[0]
            longer = max(page.rect.width, page.rect.height)
            zoom = DRAWN_SIDE / longer if longer > 0 else 1
            matrix = pymupdf.Matrix(zoom, zoom)
            return page.get_pixmap(matrix=matrix, alpha=False).tobytes("png")
    except Exception as e:  # noqa: BLE001 - a browser may still draw what MuPDF cannot
        logger.debug("SVG not drawn", error=str(e))
        return None


def with_pictures(text: str, read: Callable[[str], str]) -> tuple[str, list[str]]:
    """``text`` with its local pictures inside it, and the names not found.

    ``read`` gives the ``data:`` URL of a picture by its path, or raises
    ``ValueError`` or ``OSError``. A drawing shown as a picture loads no other file.
    """
    missing: list[str] = []

    def put_in(found: re.Match) -> str:
        path = unquote(unescape(found[3])).strip()
        if not path or _NOT_LOCAL.match(path):
            return found[0]
        try:
            return f"{found[1]}{found[2]}{read(path)}{found[2]}"
        except (OSError, ValueError):
            missing.append(path)
            return found[0]

    return _HREF.sub(put_in, text), missing


def without_pictures(text: str) -> str:
    """``text`` as a model reads it: of a picture inside only its type and size."""

    def shortened(found: re.Match) -> str:
        kind = found[0].partition(";")[0]
        return f"{kind};... {len(found[0]) * 3 // 4096} KB"

    return _INSIDE.sub(shortened, text)


__all__ = ["check_svg", "draw_svg", "with_pictures", "without_pictures"]
