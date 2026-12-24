"""Make every icon of KohakuTerrarium from the two pictures in ``source/``.

Run it from any folder after a change of a picture or of a size, and commit what it writes::

    python packaging/icons/make_icons.py

``README.md`` beside it says which system reads which file.
"""

import io
import struct
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
WHEEL_ICONS = REPO / "src" / "kohakuterrarium" / "app_icons"
WEB_PUBLIC = REPO / "src" / "kohakuterrarium-frontend" / "public"
DOCS_ASSETS = REPO / "docs" / "docs-assets"

HICOLOR_SIZES = (16, 22, 24, 32, 48, 64, 128, 256, 512)
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
FAVICON_SIZES = (16, 32, 48)
# The page on the home screen: an iPhone or iPad, then Android.
HOME_SCREEN_SIZES = (180, 192, 512)
TRAY_SIZES = (16, 20, 24, 32, 40, 48, 64)
# The entry types of an icns file: (type, pixels). The first two hold raw channels, the rest PNG.
ICNS_ARGB = (("ic04", 16), ("ic05", 32))
ICNS_PNG = (
    ("ic11", 32),
    ("ic12", 64),
    ("ic07", 128),
    ("ic13", 256),
    ("ic08", 256),
    ("ic14", 512),
    ("ic09", 512),
    ("ic10", 1024),
)

# Briefcase's Android targets.
LAUNCHER_SIZES = (48, 72, 96, 144, 192)
SPLASH_SIZES = (320, 480, 640, 960, 1280)
ADAPTIVE_SIZES = (108, 162, 216, 324, 432)

# Up to FACE_UP_TO pixels an icon shows the face, up to BUST_UP_TO the bust, above it the figure.
FACE_UP_TO = 24
BUST_UP_TO = 64
# The part of ``bust.png`` that is the face with its antlers.
FACE_BOX = (85, 0, 695, 610)

# Empty border on every side, as a part of the side.
MARGIN = 1 / 22
# Apple's grid: the shape of an icon is 824 of 1024 pixels.
MAC_MARGIN = 100 / 1024
MAC_TILE_RADIUS = 185 / 1024
# Background tile of the macOS icon, for example "#b5dced"; None leaves the figure alone.
MAC_TILE: str | None = "#b5dced"
# Every launcher mask shows the first circle of an adaptive icon; the figure ends below all masks.
ADAPTIVE_SAFE = 66 / 108
ADAPTIVE_BOTTOM = 94 / 108
SPLASH_PART = 0.6
# A system cuts its own shape out of a full tile; the head stays inside the circle of 80 %, the
# lower end stands on the edge.
HOME_SCREEN_TILE = MAC_TILE or "#b5dced"
HOME_SCREEN_SAFE = 0.8


def _source(name: str) -> Image.Image:
    picture = Image.open(HERE / "source" / f"{name}.png").convert("RGBA")
    return picture.crop(picture.getchannel("A").getbbox())


def _face() -> Image.Image:
    bust = Image.open(HERE / "source" / "bust.png").convert("RGBA")
    return bust.crop(FACE_BOX)


FIGURE, BUST, FACE = _source("figure"), _source("bust"), _face()


def art_for(size: int) -> Image.Image:
    """The part of the picture that can still be made out at ``size`` pixels."""
    if size <= FACE_UP_TO:
        return FACE
    return BUST if size <= BUST_UP_TO else FIGURE


def scaled(art: Image.Image, width: int, height: int) -> Image.Image:
    """``art`` at a new size, without a dark or light seam at its transparent edge."""
    small = art.convert("RGBa").resize((width, height), Image.LANCZOS).convert("RGBA")
    if max(width, height) <= 32:
        small = small.filter(ImageFilter.UnsharpMask(0.6, 60, 0))
    return small


def within(art: Image.Image, size: int, margin: int, low: bool = False) -> Image.Image:
    """``art`` in the middle of an empty square, or standing on its lower margin with ``low``."""
    room = size - 2 * margin
    factor = room / max(art.size)
    width, height = (max(1, round(side * factor)) for side in art.size)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    top = size - margin - height if low else (size - height) // 2
    out.paste(scaled(art, width, height), ((size - width) // 2, top))
    return out


def plain_icon(size: int, margin: float = MARGIN) -> Image.Image:
    """The icon of a system that draws no background of its own."""
    return within(art_for(size), size, int(size * margin))


def _circle(size: int, diameter: float) -> Image.Image:
    """A mask with a smooth circle in the middle."""
    many = 8
    mask = Image.new("L", (size * many, size * many), 0)
    edge = (size - diameter) / 2 * many
    ImageDraw.Draw(mask).ellipse(
        (edge, edge, size * many - 1 - edge, size * many - 1 - edge), fill=255
    )
    return mask.resize((size, size), Image.BOX)


def in_circle(
    art: Image.Image, size: int, diameter: float, bottom: float
) -> Image.Image:
    """``art`` as large as its upper half fits into the circle, with its lower end at ``bottom``."""
    grid = 256
    shape, circle = art.getchannel("A"), _circle(grid, diameter * grid)
    for percent in range(100, 10, -1):
        height = round(grid * bottom * percent / 100)
        width = round(height * art.width / art.height)
        if width > grid:
            continue
        top = round(grid * bottom) - height
        placed = Image.new("L", (grid, grid), 0)
        placed.paste(shape.resize((width, height)), ((grid - width) // 2, top))
        outside = ImageChops.subtract(placed, circle)
        if (
            not outside.crop((0, 0, grid, top + height // 2))
            .point(lambda value: 255 * (value > 128))
            .getbbox()
        ):
            break
    height = round(size * bottom * percent / 100)
    width = round(height * art.width / art.height)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(
        scaled(art, width, height),
        ((size - width) // 2, round(size * bottom) - height),
    )
    return out


def round_icon(size: int) -> Image.Image:
    """The launcher icon of an Android that asks for a round one: only the lower end is cut."""
    icon = in_circle(BUST if size <= BUST_UP_TO else FIGURE, size, 1.0, 1.0)
    icon.putalpha(ImageChops.multiply(icon.getchannel("A"), _circle(size, size)))
    return icon


def adaptive_icon(size: int) -> Image.Image:
    """The foreground of an adaptive icon; its lower end lies outside every mask."""
    return in_circle(FIGURE, size, ADAPTIVE_SAFE, ADAPTIVE_BOTTOM)


def home_screen_icon(size: int) -> Image.Image:
    """The icon of the page on a home screen: a full tile, for the system to cut."""
    out = Image.new("RGBA", (size, size), HOME_SCREEN_TILE)
    out.alpha_composite(in_circle(FIGURE, size, HOME_SCREEN_SAFE, 1.0))
    return out.convert("RGB")


def mac_icon(size: int, tile: str | None = MAC_TILE) -> Image.Image:
    """The icon on Apple's grid, alone or on a background tile."""
    if tile is None:
        return plain_icon(size, MARGIN if size <= BUST_UP_TO else MAC_MARGIN)
    many = 4
    edge, side = MAC_MARGIN * size * many, size * many - 1
    mask = Image.new("L", (size * many, size * many), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (edge, edge, side - edge, side - edge), MAC_TILE_RADIUS * size * many, fill=255
    )
    mask = mask.resize((size, size), Image.BOX)
    out = Image.new("RGBA", (size, size), tile)
    inset = round(MAC_MARGIN * size)
    room = size - 2 * inset
    art = within(art_for(size), room, max(1, round(room * 0.06)))
    drop = room - art.getchannel("A").getbbox()[3]
    out.alpha_composite(art, (inset, inset + drop))
    out.putalpha(mask)
    return out


def png_bytes(image: Image.Image) -> bytes:
    data = io.BytesIO()
    image.save(data, "PNG", optimize=True)
    return data.getvalue()


def _bitmap(image: Image.Image) -> bytes:
    """An icon entry as a 32-bit bitmap followed by its one-bit mask."""
    side = image.width
    flipped = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    row = (side + 31) // 32 * 4
    mask = bytearray(row * side)
    alpha = flipped.getchannel("A").tobytes()
    for at, value in enumerate(alpha):
        if value == 0:
            mask[at // side * row + at % side // 8] |= 0x80 >> (at % side % 8)
    header = struct.pack("<IiiHHIIiiII", 40, side, side * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    return header + flipped.tobytes("raw", "BGRA") + bytes(mask)


def ico_bytes(images: list[Image.Image]) -> bytes:
    """An ico file: bitmaps, which every reader of icons knows, and PNG from 256 pixels on."""
    entries = [
        png_bytes(image) if image.width >= 256 else _bitmap(image) for image in images
    ]
    head = struct.pack("<HHH", 0, 1, len(images))
    at = len(head) + 16 * len(images)
    for image, entry in zip(images, entries):
        side = image.width % 256
        head += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(entry), at)
        at += len(entry)
    return head + b"".join(entries)


def _packed_channel(channel: bytes) -> bytes:
    """One colour channel in the run-length code of icns."""
    out, literal, at = bytearray(), bytearray(), 0

    def flush() -> None:
        for start in range(0, len(literal), 128):
            part = literal[start : start + 128]
            out.append(len(part) - 1)
            out.extend(part)
        literal.clear()

    while at < len(channel):
        run = 1
        while (
            run < 130 and at + run < len(channel) and channel[at + run] == channel[at]
        ):
            run += 1
        if run >= 3:
            flush()
            out += bytes((run + 125, channel[at]))
        else:
            literal += channel[at : at + run]
        at += run
    flush()
    return bytes(out)


def icns_bytes(tile: str | None = MAC_TILE) -> bytes:
    """An icns file with every size of the Finder and the Dock."""
    body = b""
    for kind, size in ICNS_ARGB:
        red, green, blue, alpha = mac_icon(size, tile).split()
        entry = b"ARGB" + b"".join(
            _packed_channel(part.tobytes()) for part in (alpha, red, green, blue)
        )
        body += kind.encode() + struct.pack(">I", len(entry) + 8) + entry
    for kind, size in ICNS_PNG:
        entry = png_bytes(mac_icon(size, tile))
        body += kind.encode() + struct.pack(">I", len(entry) + 8) + entry
    return b"icns" + struct.pack(">I", len(body) + 8) + body


def icon_files() -> dict[Path, bytes]:
    """Every icon file with its content."""
    files = {
        HERE / "hicolor" / f"{size}x{size}.png": png_bytes(plain_icon(size))
        for size in HICOLOR_SIZES
    }
    for size in TRAY_SIZES:
        files[HERE / "tray" / f"{size}.png"] = png_bytes(
            within(FACE, size, size // 24, low=True)
        )
    files[HERE / "app.icns"] = icns_bytes()
    files[WHEEL_ICONS / "app.ico"] = ico_bytes([plain_icon(s) for s in ICO_SIZES])
    files[WHEEL_ICONS / "app.png"] = png_bytes(plain_icon(256))
    files[WEB_PUBLIC / "favicon.ico"] = ico_bytes(
        [plain_icon(s) for s in FAVICON_SIZES]
    )
    favicon = png_bytes(within(BUST, 192, 0))
    files[WEB_PUBLIC / "favicon.png"] = files[DOCS_ASSETS / "favicon.png"] = favicon
    for size in HOME_SCREEN_SIZES:
        tile = png_bytes(home_screen_icon(size))
        files[WEB_PUBLIC / f"favicon-tile-{size}.png"] = tile
    for size in LAUNCHER_SIZES:
        files[WHEEL_ICONS / f"app-round-{size}.png"] = png_bytes(round_icon(size))
        files[WHEEL_ICONS / f"app-square-{size}.png"] = png_bytes(plain_icon(size))
    for size in SPLASH_SIZES:
        margin = round(size * (1 - SPLASH_PART) / 2)
        splash = within(FIGURE, size, margin)
        files[WHEEL_ICONS / f"app-square-{size}.png"] = png_bytes(splash)
    for size in ADAPTIVE_SIZES:
        files[WHEEL_ICONS / f"app-adaptive-{size}.png"] = png_bytes(adaptive_icon(size))
    return files


def main() -> None:
    for path, content in icon_files().items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        print(f"{path.relative_to(REPO).as_posix()}  {len(content):,}")


if __name__ == "__main__":
    main()
