"""Pictures of a screen for a person who watches it."""

import io

from PIL import Image, ImageDraw


def for_a_person(
    image: Image.Image, fit: tuple[int, int] | None, quality: int
) -> bytes:
    """``image`` as a JPEG that is no larger than ``fit``."""
    if fit is not None:
        share = min(fit[0] / image.width, fit[1] / image.height)
        if share < 1:
            size = (round(image.width * share), round(image.height * share))
            image = image.resize(
                (max(1, size[0]), max(1, size[1])), Image.BILINEAR, reducing_gap=1.0
            )
    out = io.BytesIO()
    image.save(out, "JPEG", quality=quality)
    return out.getvalue()


def draw_pointer(image: Image.Image, x: int, y: int) -> None:
    """Draw a mouse pointer whose tip is at a point of ``image``."""
    ImageDraw.Draw(image).polygon(
        [(x, y), (x, y + 15), (x + 4, y + 11), (x + 10, y + 11)],
        fill="white",
        outline="black",
    )
