"""The picture of a sticker as a file for a chat app."""

from pathlib import Path

from PIL import Image, ImageFilter

from kohakuterrarium.stickers.pack import Sticker

SIDE = 320
EDGE = 5
# The room for the picture, with the edge around it.
INSIDE = SIDE - 2 * (EDGE + 1)
# From this much colour on a point belongs to the figure.
SOLID = 90


def file_to_send(sticker: Sticker, folder: Path) -> Path:
    """A PNG with a white edge around the figure, made once in ``folder`` (blocking).

    A chat app may show it on any ground, and not every one knows other kinds of
    pictures. One that moves goes as it is.
    """
    with Image.open(sticker.path) as image:
        if getattr(image, "is_animated", False):
            return sticker.path
        made = folder / f"{sticker.key.replace('/', '-')}.png"
        if made.is_file() and made.stat().st_mtime >= sticker.path.stat().st_mtime:
            return made
        picture = image.convert("RGBA")
    picture.thumbnail((INSIDE, INSIDE), Image.Resampling.LANCZOS)
    ground = Image.new("RGBA", (SIDE, SIDE))
    ground.paste(picture, ((SIDE - picture.width) // 2, (SIDE - picture.height) // 2))
    picture = ground
    figure = picture.getchannel("A").point(lambda value: 255 * (value > SOLID))
    edge = figure.filter(ImageFilter.MaxFilter(2 * EDGE + 1))
    whole = Image.new("RGBA", picture.size, "white")
    whole.putalpha(edge.filter(ImageFilter.GaussianBlur(1)))
    whole.alpha_composite(picture)
    folder.mkdir(parents=True, exist_ok=True)
    whole.save(made, optimize=True)
    return made


__all__ = ["file_to_send"]
