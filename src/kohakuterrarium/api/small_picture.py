"""Pictures as small as a card shows them."""

import io
from pathlib import Path

from fastapi.responses import Response

from kohakuterrarium.api.answers.content_headers import untrusted_content_headers
from kohakuterrarium.utils.deferred import deferred_module

PIL = deferred_module("PIL")
Image = deferred_module("PIL.Image")
ImageOps = deferred_module("PIL.ImageOps")

# Enough for a card on a screen with two points to the pixel.
SIDE = 720
# A smaller file is sent as it is.
WORTH_BYTES = 150 * 1024
# Modes whose color profile still fits after the conversion.
_COLORED = ("RGB", "RGBA")


def _written_as(has_holes: bool) -> str:
    """The smallest format that shows the picture; Pillow on Android writes no WebP."""
    Image.init()
    if "WEBP" in Image.SAVE:
        return "WEBP"
    return "PNG" if has_holes else "JPEG"


def small_answer(path: Path) -> Response | None:
    """The still picture at ``path`` made small, ``None`` to send the file itself.

    Requires blocking.
    """
    if path.stat().st_size < WORTH_BYTES:
        return None
    try:
        with Image.open(path) as image:
            # The second frame of a camera's MPO is no motion, it is data for its first.
            if getattr(image, "is_animated", False) and image.format != "MPO":
                return None
            # A JPEG is decoded at about the size asked for.
            image.draft("RGB", (SIDE, SIDE))
            has_holes = image.has_transparency_data
            profile = image.info.get("icc_profile") if image.mode in _COLORED else None
            picture = image.convert("RGBA" if has_holes else "RGB")
            picture.thumbnail((SIDE, SIDE), Image.Resampling.LANCZOS)
            picture = ImageOps.exif_transpose(picture)
    except (
        OSError,
        SyntaxError,
        ValueError,
        PIL.UnidentifiedImageError,
        Image.DecompressionBombError,
    ):
        return None
    kind = _written_as(has_holes)
    made = io.BytesIO()
    picture.save(made, kind, quality=82, icc_profile=profile)
    media_type = Image.MIME[kind]
    headers = {
        **untrusted_content_headers(media_type),
        "Cache-Control": "private, max-age=604800",
    }
    return Response(made.getvalue(), media_type=media_type, headers=headers)


__all__ = ["small_answer"]
