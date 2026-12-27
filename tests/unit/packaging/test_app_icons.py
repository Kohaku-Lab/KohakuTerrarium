"""The icon files that the installers and the systems read.

A size that is missing, wrong inside its file or not named by the config shows as an
empty or foreign icon only after an installation; a tile where a system takes the shape alone
is a plain square there.
"""

import importlib.util
import io
import json
import math
import re
import struct
from pathlib import Path
from xml.etree import ElementTree

import pytest
from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parents[3]
ICONS = ROOT / "packaging" / "icons"
TAURI = ROOT / "packaging" / "desktop" / "src-tauri"
WHEEL_ICONS = ROOT / "src" / "kohakuterrarium" / "app_icons"
WEB = ROOT / "src" / "kohakuterrarium-frontend" / "public"
VSCODE = ROOT / "extensions" / "vscode"
ANDROID_RES = ROOT / "packaging/android/template/app/src/main/res"

# The folders of the hicolor theme that hold programs, and the sizes Windows asks for.
HICOLOR = {16, 22, 24, 32, 48, 64, 128, 256, 512}
WINDOWS = {16, 20, 24, 32, 40, 48, 64, 128, 256}
MAC = {"ic04", "ic05", "ic07", "ic08", "ic09", "ic10", "ic11", "ic12", "ic13", "ic14"}


@pytest.fixture(scope="module")
def bundle() -> dict:
    return json.loads((TAURI / "tauri.conf.json").read_text(encoding="utf-8"))["bundle"]


def _ico(path: Path) -> dict[int, bytes]:
    """The entries of an ico file by the size its directory states."""
    data = path.read_bytes()
    count = struct.unpack_from("<H", data, 4)[0]
    entries = {}
    for at in range(6, 6 + 16 * count, 16):
        side, length, start = data[at] or 256, *struct.unpack_from("<II", data, at + 8)
        entries[side] = data[start : start + length]
    return entries


def _icns(path: Path) -> dict[str, bytes]:
    data = path.read_bytes()
    assert struct.unpack_from(">I", data, 4)[0] == len(data)
    entries, at = {}, 8
    while at < len(data):
        length = struct.unpack_from(">I", data, at + 4)[0]
        entries[data[at : at + 4].decode()] = data[at + 8 : at + length]
        at += length
    return entries


def _border(image: Image.Image) -> int:
    """How many empty pixels lie around the picture on its narrowest side."""
    left, top, right, bottom = image.convert("RGBA").getchannel("A").getbbox()
    return min(left, top, image.width - right, image.height - bottom)


def test_linux_gets_a_picture_for_every_folder_of_the_icon_theme(bundle):
    named = [TAURI / name for name in bundle["icon"] if name.endswith(".png")]
    sizes = [Image.open(path).size for path in named]
    assert set(sizes) == {(side, side) for side in HICOLOR}
    # The first one is the icon of the window; a small one would be blown up there.
    assert sizes[0][0] >= 128
    for path in named:
        picture = Image.open(path)
        assert path.stem == f"{picture.width}x{picture.height}"
        if picture.width >= 32:
            assert _border(picture) >= 1, path.name


def test_a_linux_desktop_connects_the_window_with_the_desktop_file(bundle):
    # KDE looks for a desktop file named like the id of the window, GNOME for its
    # StartupWMClass; Tauri names the file like the product.
    product = json.loads((TAURI / "tauri.conf.json").read_text("utf-8"))["productName"]
    shell = (TAURI / "src" / "lib.rs").read_text(encoding="utf-8")
    assert f'const LINUX_APP_ID: &str = "{product}";' in shell
    for package in ("deb", "rpm"):
        template = TAURI / bundle["linux"][package]["desktopTemplate"]
        lines = template.read_text(encoding="utf-8").splitlines()
        assert "StartupWMClass={{name}}" in lines and "Icon={{icon}}" in lines


def test_windows_finds_every_size_in_every_place(bundle):
    installer = bundle["windows"]["nsis"]
    named = [name for name in bundle["icon"] if name.endswith(".ico")]
    named += [installer["installerIcon"], installer["uninstallerIcon"]]
    assert {(TAURI / name).resolve() for name in named} == {WHEEL_ICONS / "app.ico"}

    entries = _ico(WHEEL_ICONS / "app.ico")
    assert set(entries) == WINDOWS
    for side, entry in entries.items():
        if entry.startswith(b"\x89PNG"):
            assert side == 256
            assert Image.open(io.BytesIO(entry)).size == (side, side)
        else:
            # The height of a bitmap in an ico counts its mask as well.
            assert struct.unpack_from("<Iii", entry) == (40, side, 2 * side)
            assert len(entry) == 40 + side * side * 4 + (side + 31) // 32 * 4 * side
    for side in WINDOWS - {16, 20}:
        icon = Image.open(WHEEL_ICONS / "app.ico")
        icon.size = (side, side)
        assert _border(icon) >= 1, side


def test_macos_finds_every_size_with_the_margin_of_its_grid(bundle):
    named = [TAURI / name for name in bundle["icon"] if name.endswith(".icns")]
    entries = _icns(named[0])
    assert len(named) == 1 and set(entries) == MAC
    assert entries["ic04"][:4] == entries["ic05"][:4] == b"ARGB"
    for kind, side in {"ic07": 128, "ic08": 256, "ic09": 512, "ic10": 1024}.items():
        picture = Image.open(io.BytesIO(entries[kind]))
        assert picture.size == (side, side)
        assert _border(picture) >= side * 95 // 1024


def _antlers(path: Path) -> list[tuple[float, float]]:
    """Where the antlers are, as parts of the side from the middle: light blue, in the upper third."""
    picture = Image.open(path).convert("RGBA").resize((216, 216))
    found = []
    for at in range(216 * 80):
        red, _, blue, alpha = picture.getpixel((at % 216, at // 216))
        if alpha > 200 and blue > 190 and blue - red > 60:
            found.append((at % 216 / 216 - 0.5, at // 216 / 216 - 0.5))
    assert len(found) > 500, path.name
    return found


@pytest.mark.parametrize(
    ("folder", "names", "radius"),
    [
        # A launcher shows a circle of 72 of the 108 parts, a home screen at least one of 80 %.
        (WHEEL_ICONS, "app-adaptive-*.png", 36 / 108),
        (WEB, "favicon-tile-*[!0].png", 0.4),
    ],
)
def test_a_circle_cut_by_android_leaves_the_antlers_whole(folder, names, radius):
    paths = list(folder.glob(names))
    assert paths
    for path in paths:
        assert path.stem.endswith(f"-{Image.open(path).width}")
        far = max(math.hypot(across, down) for across, down in _antlers(path))
        assert far <= radius + 0.005, path.name


def _face(path: Path, side: int = 200) -> list[int]:
    """How much ink the cheeks, the eyes and the hair of a mark have: 0 is none, 255 is full."""
    alpha = Image.open(path).convert("RGBA").getchannel("A")
    alpha = alpha.crop(alpha.getbbox()).resize((side, side * 97 // 100))
    spots = ((100, 146), (72, 137), (128, 137), (100, 85), (22, 160))
    return [
        round(ImageStat.Stat(alpha.crop((x - 4, y - 5, x + 4, y + 5))).mean[0])
        for x, y in spots
    ]


def test_the_mark_that_a_system_colours_has_a_face_of_lines():
    marks = [*ANDROID_RES.glob("drawable-*/kt_notice.png")]
    marks += ANDROID_RES.glob("drawable-*/kt_icon_mark.png")
    assert len(marks) == 6
    for path in marks:
        # A tile, or a filled face, would have ink on the cheeks: on one ground her face were dark.
        cheek, *eyes, fringe, tail = _face(path)
        assert cheek < 40 and min(eyes) > 70 and min(fringe, tail) > 180, path


def test_the_pair_is_drawn_for_opposite_grounds():
    light, dark = (
        _face(ICONS / "mark" / f"{ground}.png") for ground in ("light", "dark")
    )
    assert light[0] < 40 and min(light[1:]) > 200
    assert dark[0] > 200 and max(dark[1:3]) < 60 and min(dark[3:]) > 200


def test_the_bar_of_vs_code_gets_the_mark_as_a_shape_for_both_its_widths():
    bar = json.loads((VSCODE / "package.json").read_text("utf-8"))["contributes"]
    path = VSCODE / bar["viewsContainers"]["activitybar"][0]["icon"]
    picture = ElementTree.parse(path).getroot()
    shapes = [e for e in picture.iter() if e.tag.endswith(("path", "rect", "image"))]
    assert [shape.get("class") for shape in shapes] == ["wide", "compact"]


def test_the_launcher_icon_of_android_has_its_three_layers():
    names = r"@(?:drawable|mipmap)/(\w+)"
    for name in ("ic_launcher.xml", "ic_launcher_round.xml"):
        text = (ANDROID_RES / "mipmap-anydpi-v26" / name).read_text("utf-8")
        layers = re.findall(names, text)
        assert layers == ["kt_icon_ground", "ic_launcher_foreground", "kt_icon_mark"]
    ours = {path.stem for path in ANDROID_RES.rglob("drawable*/*")}
    widget = {"kt_widget_count", "kt_widget_ground"}
    assert ours == {"kt_icon_ground", "kt_icon_mark", "kt_notice"} | widget


def test_every_drawing_the_app_asks_for_is_there():
    # Android looks a name up while the app runs; a notification without its icon ends the app.
    asked = set()
    for path in (ANDROID_RES.parent / "java").rglob("*.java"):
        for call in re.findall(r'"drawable",([^;]*);', path.read_text("utf-8")):
            asked |= set(re.findall(r'"(kt_\w+)"', call))
    assert "kt_notice" in asked
    assert asked <= {path.stem for path in ANDROID_RES.rglob("drawable*/*")}


@pytest.mark.timeout(180)
def test_the_files_are_what_the_script_makes_of_the_pictures():
    spec = importlib.util.spec_from_file_location("make_icons", ICONS / "make_icons.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    made = script.icon_files()
    assert WEB / "favicon.ico" in made
    for path, content in made.items():
        assert path.is_file(), path
        if path.suffix in (".xml", ".svg"):
            assert path.read_text("utf-8") == content.decode()
            continue
        new = Image.open(io.BytesIO(content)).convert("RGBA")
        kept = Image.open(path).convert("RGBA")
        assert new.size == kept.size, path
        # Another version of the picture library may round differently.
        assert max(ImageStat.Stat(ImageChops.difference(new, kept)).mean) < 0.5, path
    # No icon stands beside them that the script does not make, and so would stay behind.
    # Of the website and the README only the icons are its own.
    folders = {path.parent for path in made} - {ROOT / "images" / "readme"}
    folders = {folder for folder in folders if ROOT / "site" not in folder.parents}
    kinds = {".png", ".ico", ".icns", ".webp", ".svg", ".bmp"}
    present = {
        path for folder in folders for path in folder.iterdir() if path.suffix in kinds
    }
    assert present == {
        path for path in made if path.parent in folders and path.suffix in kinds
    }
