"""Image files a creature puts on the canvas."""

import hashlib
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.tools.media.svg import check_svg
from kohakuterrarium.core.tools.output import artifact_served_url, safe_name
from kohakuterrarium.session.pearls.record import IMAGE_TYPES
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.logging import get_logger

PIL = deferred_module("PIL")
Image = deferred_module("PIL.Image")

logger = get_logger(__name__)

MAX_IMAGE_BYTES = 20 * 1024 * 1024
SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"})
_SUFFIX_OF_FORMAT = {"PNG": "png", "JPEG": "jpg", "GIF": "gif", "WEBP": "webp"}


@dataclass(frozen=True)
class Picture:
    """A checked image file."""

    path: Path
    data: bytes
    suffix: str

    @property
    def media_type(self) -> str:
        return IMAGE_TYPES[self.suffix]


def load_picture(path: Path) -> Picture:
    """Read and verify the image file ``path``; raises ``ValueError`` saying why not."""
    if path.suffix.lower() not in SUFFIXES:
        raise ValueError(
            f"Unsupported image format {path.suffix!r}. "
            f"Supported: {', '.join(sorted(SUFFIXES))}."
        )
    size = path.stat().st_size
    if size > MAX_IMAGE_BYTES:
        raise ValueError(
            f"Image too large ({size // 1024}KB). "
            f"Max: {MAX_IMAGE_BYTES // (1024 * 1024)}MB."
        )
    data = path.read_bytes()
    if path.suffix.lower() == ".svg":
        check_svg(data)
        return Picture(path, data, "svg")
    suffix = _SUFFIX_OF_FORMAT.get(_format_of(data) or "")
    if suffix is None:
        raise ValueError(
            f"File {path.name} is not a valid image, or its format is unsupported "
            "(need PNG / JPEG / WEBP / GIF / SVG)."
        )
    return Picture(path, data, suffix)


def drawing(name: str, text: str) -> Picture:
    """The SVG ``text`` as a picture; raises ``ValueError`` when it is none."""
    data = text.encode("utf-8")
    check_svg(data)
    return Picture(Path(f"{safe_name(name)[:60]}.svg"), data, "svg")


def keep_picture(store: Any, picture: Picture) -> tuple[str, str]:
    """``(URL, artifact path)`` of a copy in the session; the path is empty without one."""
    if store is not None and hasattr(store, "write_artifact"):
        digest = hashlib.sha256(picture.data).hexdigest()
        relative = f"canvas_images/{digest}/{_safe_name(picture.path.name)}"
        try:
            written = store.write_artifact(relative, picture.data)
            return artifact_served_url(store, relative, written), relative
        except Exception as e:
            logger.warning("Image not copied into the session", error=str(e))
    return picture.path.resolve().as_uri(), ""


def _safe_name(name: str) -> str:
    cleaned = "".join(c if c.isalnum() or c in "._-" else "_" for c in name.strip())
    return cleaned or "image.png"


def _format_of(data: bytes) -> str | None:
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
        with Image.open(io.BytesIO(data)) as image:
            found = image.format
            image.load()
        return found
    except (PIL.UnidentifiedImageError, OSError, ValueError, SyntaxError) as e:
        logger.debug("Image verification failed", error=str(e))
        return None


__all__ = ["Picture", "drawing", "keep_picture", "load_picture"]
