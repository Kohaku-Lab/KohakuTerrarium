"""Pictures as small as a card shows them."""

import io
from pathlib import Path

from fastapi.responses import Response

from kohakuterrarium.api.answers.content_headers import untrusted_content_headers
from kohakuterrarium.utils.deferred import deferred_module

PIL = deferred_module("PIL")
Image = deferred_module("PIL.Image")

# Enough for a card on a screen with two points to the pixel.
SIDE = 720
# A smaller file is sent as it is.
WORTH_BYTES = 150 * 1024
_WEBP = "image/webp"


def small_answer(path: Path) -> Response | None:
    """The still picture at ``path`` made small, ``None`` to send the file itself.

    Requires blocking.
    """
    if path.stat().st_size < WORTH_BYTES:
        return None
    try:
        with Image.open(path) as image:
            if getattr(image, "is_animated", False):
                return None
            # A JPEG is decoded at about the size asked for.
            image.draft("RGB", (SIDE, SIDE))
            has_holes = image.has_transparency_data
            picture = image.convert("RGBA" if has_holes else "RGB")
    except (
        OSError,
        ValueError,
        PIL.UnidentifiedImageError,
        Image.DecompressionBombError,
    ):
        return None
    picture.thumbnail((SIDE, SIDE), Image.Resampling.LANCZOS)
    made = io.BytesIO()
    picture.save(made, "WEBP", quality=82)
    headers = {
        **untrusted_content_headers(_WEBP),
        "Cache-Control": "private, max-age=604800",
    }
    return Response(made.getvalue(), media_type=_WEBP, headers=headers)


__all__ = ["small_answer"]
