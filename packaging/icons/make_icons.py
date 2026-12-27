"""Make every icon of KohakuTerrarium from the pictures in ``source/``.

Run it from any folder after a change of a picture, a colour or a size, and commit what it writes::

    python packaging/icons/make_icons.py

``README.md`` beside it says which system reads which file.
"""

import io
import math
import re
import struct
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
WHEEL_ICONS = REPO / "src" / "kohakuterrarium" / "app_icons"
WEB_PUBLIC = REPO / "src" / "kohakuterrarium-frontend" / "public"
WEB_MARKS = REPO / "src" / "kohakuterrarium-frontend" / "src" / "design" / "marks"
DOCS_ASSETS = REPO / "docs" / "docs-assets"
VSCODE_MEDIA = REPO / "extensions" / "vscode" / "media"
# The website and the pictures of the README are not on every branch.
SITE_ASSETS = REPO / "site" / "src" / "assets"
README_IMAGES = REPO / "images" / "readme"
ANDROID_RES = REPO / "packaging/android/template/app/src/main/res"
SETUP_PICTURES = REPO / "packaging/desktop/src-tauri/setup/pictures"

HICOLOR_SIZES = (16, 22, 24, 32, 48, 64, 128, 256, 512)
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
FAVICON_SIZES = (16, 32, 48)
# The page as an app: on a home screen of Android, or a window of Chrome or Edge.
INSTALLED_SIZES = (192, 512)
IPHONE_SIZE = 180
# The mark in the page: the rail at 100 % and at 200 %, and the largest place at 300 %.
PAGE_MARK_SIZES = (28, 56, 168)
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
# The pictures of the Windows installers, each for a screen at 200 % or more.
SIDE_SIZE = (410, 785)
HEAD_SIZE = (375, 142)
MSI_FIRST_SIZE = (986, 624)
MSI_HEAD_SIZE = (986, 116)
# The mark in the status bar of a phone, 24 dp, by the density of the screen.
NOTICE_SIZES = {"mdpi": 24, "hdpi": 36, "xhdpi": 48, "xxhdpi": 72, "xxxhdpi": 96}

# The ground from top to bottom, and the line around the figure.
GROUND = ("#38568A", "#1A2B4B")
OUTLINE = "#F5B63F"
# The ground of the small icons: on a dark bar the tile keeps its edge.
GROUND_SMALL = ("#5375B3", "#284069")
# The warm stone of the page in light, beside the white of a setup window.
GROUND_SETUP = ("#F4EFE8", "#E3DDD5")
# Apple's grid: the tile is 824 of 1024 pixels, its corners 185.
MAC_TILE = 824 / 1024
CORNER = 185 / 824
# An adaptive icon has 108 parts, of which a launcher shows the 72 in the middle.
ADAPTIVE = 108 / 72
SPLASH_PART = 0.6


class View(NamedTuple):
    """Where the figure stands: its width, left and upper end and outline as parts of the tile."""

    width: float
    left: float
    top: float
    line: float = 11 / 824


def _centred(width: float, top: float) -> View:
    return View(width, (1 - width) / 2, top)


WHOLE = _centred(1.27, 0.03)
# The antlers stay inside the circle that a launcher cuts, and inside the 80 % that every
# system keeps of a "maskable" icon.
IN_A_CIRCLE = _centred(1.14, 0.085)
MASKABLE = _centred(0.98, 0.16)
# Up to HEAD_UP_TO pixels an icon shows the head alone, up to CALM_UP_TO without the strands
# of the hair and with larger eyes.
HEAD_UP_TO = 32
CALM_UP_TO = 24
HEAD = View(1.355, -0.196, 0.011)

# Of the picture, in its own pixels: the face with its fringe, the irises.
FACE = ((392, 474), (517, 334), (732, 334), (877, 474), (912, 534), (902, 674))
FACE += ((867, 774), (757, 824), (597, 824), (467, 774), (397, 694))
EYES = ((535, 672), (801, 632))
EYE, EYE_LARGER = 88, 1.2
HAIR = (243, 230, 247)
# What makes the calm hair darker, so that it shows on white and beside the face.
SHADE = (238, 228, 249)


# Its size in a themed icon of Android, whose safe circle is 66 of 108 parts.
MARK_THEMED = 56 / 108
# The two inks where KT chooses the colours itself: the first on a light ground, the second on a dark one.
MARK_INKS = {"light": "#262E4F", "dark": "#F5EBF5"}


def _source() -> Image.Image:
    picture = Image.open(HERE / "source" / "figure.png").convert("RGBA")
    return picture.crop(picture.getchannel("A").getbbox())


FIGURE = _source()


def _soft(size: tuple[int, int], points: tuple, blur: int) -> Image.Image:
    """A mask of the shape between ``points`` with a soft edge."""
    mask = Image.new("L", size)
    ImageDraw.Draw(mask).polygon(points, fill=255)
    return mask.filter(ImageFilter.GaussianBlur(blur))


def _closed(picture: Image.Image, width: int) -> Image.Image:
    """``picture`` without the dark lines, or holes, that are narrower than ``width``."""
    wide, high = picture.size
    room = Image.new(picture.mode, (wide + 2 * width, high + 2 * width))
    if picture.mode == "RGB":
        room.paste(HAIR, (0, 0, *room.size))
    room.paste(picture, (width, width))
    # Narrow filters one after the other give what a wide one does, in a tenth of the time.
    for step in (ImageFilter.MaxFilter(3), ImageFilter.MinFilter(3)):
        for _ in range(width // 2):
            room = room.filter(step)
    return room.crop((width, width, width + wide, width + high))


@lru_cache
def calm_figure() -> Image.Image:
    """The figure for small icons: strands that would be noise are gone, face and eyes are clearer."""
    alpha = FIGURE.getchannel("A")
    picture = Image.new("RGB", FIGURE.size, HAIR)
    picture.paste(FIGURE.convert("RGB"), mask=alpha)
    shape = _closed(alpha, 19)
    calm = _closed(picture.filter(ImageFilter.GaussianBlur(4)), 41)
    calm = calm.filter(ImageFilter.GaussianBlur(3))
    calm = ImageChops.multiply(calm, Image.new("RGB", calm.size, SHADE))
    clear = picture.filter(ImageFilter.MinFilter(5))
    calm.paste(clear, mask=_soft(calm.size, FACE, 8))
    side = round(2 * EYE * EYE_LARGER)
    for x, y in EYES:
        eye = clear.crop((x - EYE, y - EYE, x + EYE, y + EYE)).resize((side, side))
        round_mask = Image.new("L", (side, side))
        ImageDraw.Draw(round_mask).ellipse((4, 4, side - 4, side - 4), fill=255)
        round_mask = round_mask.filter(ImageFilter.GaussianBlur(5))
        calm.paste(eye, (x - side // 2, y - side // 2 + 8), round_mask)
    calm.putalpha(shape)
    return calm


def mark_path(name: str) -> str:
    """The outlines of a drawing of ``source/mark/``, on a square of 1000 units."""
    text = (HERE / "source" / "mark" / f"{name}.svg").read_text(encoding="utf-8")
    return re.search(r' d="([^"]*)"', text).group(1)


@lru_cache
def mark(name: str, ink: str = "#FFFFFF") -> Image.Image:
    """KT in one colour."""
    shape = Image.new("1", (2000, 2000))
    for line in mark_path(name).replace("\n", "").strip("MZ").split("ZM"):
        points = [tuple(2 * int(side) for side in p.split()) for p in line.split("L")]
        layer = Image.new("1", shape.size)
        ImageDraw.Draw(layer).polygon(points, fill=1)
        # An outline inside another one is a hole.
        shape = ImageChops.logical_xor(shape, layer)
    out = Image.new("RGBA", shape.size, (*ImageColor.getrgb(ink), 0))
    out.putalpha(shape.convert("L"))
    return out


def scaled(art: Image.Image, width: int, height: int) -> Image.Image:
    """``art`` at a new size, without a dark or light seam at its transparent edge."""
    return art.convert("RGBa").resize((width, height), Image.LANCZOS).convert("RGBA")


def placed(art: Image.Image, view: View, side: int, around: float = 1) -> Image.Image:
    """``art`` with its outline on an empty square; its middle ``side`` pixels are the tile, of ``around`` tiles."""
    whole = round(side * around)
    room = (whole - side) / 2
    width = round(side * view.width)
    art = scaled(art, width, round(width * art.height / art.width))
    x, y = room + side * view.left, room + side * view.top
    out = Image.new("RGBA", (whole, whole), (*ImageColor.getrgb(OUTLINE), 0))

    def put(layer: Image.Image, right: float, down: float) -> None:
        sheet = Image.new("RGBA", out.size, (*ImageColor.getrgb(OUTLINE), 0))
        sheet.paste(layer, (round(x + right), round(y + down)))
        out.alpha_composite(sheet)

    if view.line:
        line = Image.new("RGBA", art.size, OUTLINE)
        line.putalpha(art.getchannel("A"))
        for step in range(28):
            turn = step / 14 * math.pi
            far = side * view.line
            put(line, math.cos(turn) * far, math.sin(turn) * far)
    put(art, 0, 0)
    return out


def ground_at(part: float, colours: tuple[str, str] = GROUND) -> tuple[int, int, int]:
    """The colour of the ground at ``part`` of the height of the tile."""
    top, low = map(ImageColor.getrgb, colours)
    return tuple(round(a + (b - a) * part) for a, b in zip(top, low))


@lru_cache
def full_tile(
    view: View,
    calm: bool = False,
    side: int = 1648,
    colours: tuple[str, str] = GROUND,
) -> Image.Image:
    """The icon as a full square, large, for a system or ``rounded`` to cut."""
    ground = Image.new("RGB", (1, side))
    for y in range(side):
        ground.putpixel((0, y), ground_at((y + 0.5) / side, colours))
    out = ground.resize((side, side)).convert("RGBA")
    out.alpha_composite(placed(calm_figure() if calm else FIGURE, view, side))
    return out


def square(size: int, view: View | None = None) -> Image.Image:
    """The icon as a full square of ``size`` pixels, drawn so that the face can be made out."""
    if view is None and size <= HEAD_UP_TO:
        calm = size <= CALM_UP_TO
        view = HEAD._replace(line=1 / size)
        small = full_tile(view, calm, size * 40, GROUND_SMALL)
        small = small.resize((size, size), Image.LANCZOS)
        return small.filter(ImageFilter.UnsharpMask(0.6, 110 if calm else 80, 0))
    if view is None:
        view = WHOLE._replace(line=max(WHOLE.line, 1 / size))
    return full_tile(view).resize((size, size), Image.LANCZOS)


def _shape(size: int, corner: float) -> Image.Image:
    many = 8 if size < 512 else 4
    mask = Image.new("L", (size * many, size * many))
    edge = size * many - 1
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, edge, edge), corner * edge, fill=255)
    return mask.resize((size, size), Image.BOX)


def rounded(size: int, margin: int = 0, corner: float = CORNER) -> Image.Image:
    """The icon with its corners, ``margin`` empty pixels on every side."""
    side = size - 2 * margin
    tile = square(side)
    tile.putalpha(_shape(side, corner))
    out = Image.new("RGBA", (size, size))
    out.paste(tile, (margin, margin))
    return out


def plain_icon(size: int) -> Image.Image:
    """The icon of a system that draws no tile of its own; the smallest use every pixel."""
    return rounded(size, 0 if size < 24 else max(1, size // 32))


def tray_icon(size: int) -> Image.Image:
    """The icon of a place that is never larger than some 24 points: the head, up to the edge."""
    if size <= HEAD_UP_TO:
        tile = square(size)
    else:
        head = full_tile(HEAD._replace(line=1 / 32), colours=GROUND_SMALL)
        tile = head.resize((size, size), Image.LANCZOS)
    tile.putalpha(_shape(size, CORNER))
    return tile


def mac_icon(size: int) -> Image.Image:
    """The icon on Apple's grid; in a list of the Finder it is a little larger."""
    return rounded(
        size, max(1, size // 16) if size <= 32 else round(size * (1 - MAC_TILE) / 2)
    )


def full_icon(size: int, view: View | None = None) -> Image.Image:
    """The icon as a full square without transparency, for a system that cuts its own shape."""
    return square(size, view).convert("RGB")


def adaptive_icon(size: int) -> Image.Image:
    """The upper layer of an adaptive icon."""
    return scaled(placed(FIGURE, IN_A_CIRCLE, 1152, ADAPTIVE), size, size)


def mark_icon(name: str, size: int, part: float = 1) -> Image.Image:
    """The mark in white in the middle of an empty square, of whose side it takes ``part``."""
    side = round(size * part)
    out = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    out.paste(scaled(mark(name), side, side), ((size - side) // 2,) * 2)
    return out


# A picture in a page knows its own size, so one file has the drawing for each of the two bars.
MARK_SVG = """\
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000" fill="#d7dae0" fill-rule="evenodd">
<!-- Written by packaging/icons/make_icons.py. -->
<style>
.compact {{ display: none }}
@media (max-width: 20px) {{ .compact {{ display: inline }} .wide {{ display: none }} }}
</style>
<path class="wide" d="{wide}"/>
<path class="compact" d="{compact}"/>
</svg>
"""


def mark_svg() -> bytes:
    """The mark for the activity bar of VS Code: 24 pixels wide, 16 in its compact form."""
    wide, compact = mark_path("mark-small"), mark_path("mark-16")
    return MARK_SVG.format(wide=wide, compact=compact).encode()


ANDROID_GROUND = """\
<?xml version="1.0" encoding="utf-8"?>
<!-- Written by packaging/icons/make_icons.py: the lower layer of the launcher icon. -->
<shape xmlns:android="http://schemas.android.com/apk/res/android" android:shape="rectangle">
    <gradient android:angle="270" android:startColor="{start}" android:endColor="{end}" />
</shape>
"""


def android_ground() -> bytes:
    """The ground as a layer of 108 parts, whose middle 72 have the colours of the tile."""
    over = (ADAPTIVE - 1) / 2
    start, end = ("#%02X%02X%02X" % ground_at(part) for part in (-over, 1 + over))
    return ANDROID_GROUND.format(start=start, end=end).encode()


def _resting(
    size: tuple[int, int], wide: float, low: float, middle: float
) -> Image.Image:
    """KT ``wide`` pixels wide on an empty sheet, ``low`` of her height below its lower end."""
    art = scaled(FIGURE, round(wide), round(wide * FIGURE.height / FIGURE.width))
    sheet = Image.new("RGBA", size)
    sheet.paste(
        art,
        (round(middle - art.width / 2), round(size[1] - art.height * (1 - low))),
    )
    return sheet


def setup_side(size: tuple[int, int] = SIDE_SIZE) -> Image.Image:
    """The tall picture of the first and the last page: KT rests at the lower end, on warm stone."""
    width, height = size
    ground = Image.new("RGB", (1, height))
    for y in range(height):
        ground.putpixel((0, y), ground_at((y + 0.5) / height, GROUND_SETUP))
    out = ground.resize(size).convert("RGBA")
    out.alpha_composite(_resting(size, width * WHOLE.width, 0.03, width / 2))
    return out.convert("RGB")


def setup_head(size: tuple[int, int]) -> Image.Image:
    """The head of the other pages: KT looks over its line at the right end, on white."""
    out = Image.new("RGBA", size, "white")
    wide = size[1] * 1.28
    out.alpha_composite(_resting(size, wide, 0.27, size[0] - wide * 0.62))
    return out.convert("RGB")


def msi_first() -> Image.Image:
    """The first page of the .msi, whose picture is the whole page with the text upon it."""
    out = Image.new("RGB", MSI_FIRST_SIZE, "white")
    out.paste(setup_side((round(MSI_FIRST_SIZE[0] * 164 / 493), MSI_FIRST_SIZE[1])))
    return out


def bmp_bytes(image: Image.Image) -> bytes:
    data = io.BytesIO()
    image.save(data, "BMP")
    return data.getvalue()


def png_bytes(image: Image.Image) -> bytes:
    data = io.BytesIO()
    image.save(data, "PNG", optimize=True)
    return data.getvalue()


def webp_bytes(image: Image.Image) -> bytes:
    data = io.BytesIO()
    image.save(data, "WEBP", quality=92, method=6, alpha_quality=100)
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


def icns_bytes() -> bytes:
    """An icns file with every size of the Finder and the Dock."""
    body = b""
    for kind, size in ICNS_ARGB:
        red, green, blue, alpha = mac_icon(size).split()
        entry = b"ARGB" + b"".join(
            _packed_channel(part.tobytes()) for part in (alpha, red, green, blue)
        )
        body += kind.encode() + struct.pack(">I", len(entry) + 8) + entry
    for kind, size in ICNS_PNG:
        entry = png_bytes(mac_icon(size))
        body += kind.encode() + struct.pack(">I", len(entry) + 8) + entry
    return b"icns" + struct.pack(">I", len(body) + 8) + body


def _site_files() -> dict[Path, bytes]:
    """The tab and the header of the website, and the title of the README, where they are."""
    logo = webp_bytes(tray_icon(96))
    files = {
        SITE_ASSETS / "favicon.png": png_bytes(tray_icon(64)),
        SITE_ASSETS / "logo.webp": logo,
        README_IMAGES / "logo.webp": logo,
    }
    return {path: data for path, data in files.items() if path.parent.is_dir()}


def icon_files() -> dict[Path, bytes]:
    """Every icon file with its content."""
    made = {
        HERE / "hicolor" / f"{size}x{size}.png": plain_icon(size)
        for size in HICOLOR_SIZES
    }
    made |= {HERE / "tray" / f"{size}.png": tray_icon(size) for size in TRAY_SIZES}
    made[WHEEL_ICONS / "app.png"] = plain_icon(256)
    made[WHEEL_ICONS / "app-mac.png"] = mac_icon(512)
    made[WEB_PUBLIC / "favicon.png"] = plain_icon(192)
    made[WEB_PUBLIC / "favicon-512.png"] = plain_icon(512)
    made[WEB_PUBLIC / f"favicon-tile-{IPHONE_SIZE}.png"] = full_icon(IPHONE_SIZE)
    for size in INSTALLED_SIZES:
        made[WEB_PUBLIC / f"favicon-tile-{size}.png"] = full_icon(size, MASKABLE)
    made[DOCS_ASSETS / "favicon.png"] = tray_icon(64)
    made[VSCODE_MEDIA / "kohaku-icon.png"] = plain_icon(256)
    made[VSCODE_MEDIA / "kohaku-tab.png"] = tray_icon(32)
    for size in LAUNCHER_SIZES:
        made[WHEEL_ICONS / f"app-round-{size}.png"] = rounded(size, corner=0.5)
        made[WHEEL_ICONS / f"app-square-{size}.png"] = plain_icon(size)
    for size in SPLASH_SIZES:
        splash = rounded(size, round(size * (1 - SPLASH_PART) / 2))
        made[WHEEL_ICONS / f"app-square-{size}.png"] = splash
    for size in ADAPTIVE_SIZES:
        made[WHEEL_ICONS / f"app-adaptive-{size}.png"] = adaptive_icon(size)
    for density, size in NOTICE_SIZES.items():
        made[ANDROID_RES / f"drawable-{density}" / "kt_notice.png"] = mark_icon(
            "mark-24" if size <= 24 else "mark-small", size
        )
    one_colour = mark_icon("mark", max(ADAPTIVE_SIZES), MARK_THEMED)
    made[ANDROID_RES / "drawable-xxxhdpi" / "kt_icon_mark.png"] = one_colour
    for ground, ink in MARK_INKS.items():
        made[HERE / "mark" / f"{ground}.png"] = scaled(mark(ground, ink), 512, 512)
        small = scaled(mark(f"{ground}-small", ink), 48, 48)
        made[HERE / "mark" / f"{ground}-48.png"] = small
    files = {path: png_bytes(image) for path, image in made.items()}
    marks = {
        WEB_MARKS / f"kt-mark-{size}.webp": webp_bytes(tray_icon(size))
        for size in PAGE_MARK_SIZES
    }
    setup = {
        SETUP_PICTURES / "side.bmp": bmp_bytes(setup_side()),
        SETUP_PICTURES / "head.bmp": bmp_bytes(setup_head(HEAD_SIZE)),
        SETUP_PICTURES / "msi-first.bmp": bmp_bytes(msi_first()),
        SETUP_PICTURES / "msi-head.bmp": bmp_bytes(setup_head(MSI_HEAD_SIZE)),
    }
    return (
        files
        | marks
        | setup
        | _site_files()
        | {
            HERE / "app.icns": icns_bytes(),
            WHEEL_ICONS
            / "app.ico": ico_bytes([plain_icon(size) for size in ICO_SIZES]),
            WEB_PUBLIC
            / "favicon.ico": ico_bytes([tray_icon(s) for s in FAVICON_SIZES]),
            ANDROID_RES / "drawable" / "kt_icon_ground.xml": android_ground(),
            VSCODE_MEDIA / "kohaku-mark.svg": mark_svg(),
        }
    )


def main() -> None:
    for path, content in icon_files().items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        print(f"{path.relative_to(REPO).as_posix()}  {len(content):,}")


if __name__ == "__main__":
    main()
