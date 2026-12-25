"""The picture of a sheet, out of one that shows it together with its window."""

from PIL import Image, ImageStat

from kohakuterrarium.computer.macos.hand.sight import DeskWindow


def sheet_alone(
    together: Image.Image,
    alone: Image.Image | None,
    sheet: DeskWindow,
    main: DeskWindow | None,
) -> Image.Image:
    """The sharp picture of the sheet ``alone``, unless it lacks what the sheet shows;
    then the part of ``together`` that has it."""
    part = cut_out(together, sheet, main) if main is not None else None
    if alone is None:
        return part or together
    is_empty = part is not None and _contrast(alone) < _contrast(part) / 2
    return part if is_empty else alone


def _contrast(picture: Image.Image) -> float:
    return ImageStat.Stat(picture.convert("L")).stddev[0]


def cut_out(
    picture: Image.Image, sheet: DeskWindow, main: DeskWindow
) -> Image.Image | None:
    """The part of ``picture`` that shows ``sheet``.

    macOS gives a picture as large as the sheet, with the window and its sheet in it,
    made small enough to fit from the upper left corner on.
    """
    left, top = min(sheet.x, main.x), min(sheet.y, main.y)
    width = max(sheet.x + sheet.width, main.x + main.width) - left
    height = max(sheet.y + sheet.height, main.y + main.height) - top
    if min(width, height, sheet.width, sheet.height) <= 0:
        return None
    fits = min(picture.width / width, picture.height / height)
    x, y = (sheet.x - left) * fits, (sheet.y - top) * fits
    box = x, y, x + sheet.width * fits, y + sheet.height * fits
    return picture.crop(tuple(round(side) for side in box))
