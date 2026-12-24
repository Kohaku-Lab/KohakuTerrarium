"""The icon files that the installers and the systems read.

A size that is missing, wrong inside its file or not named by the config shows as an
empty or foreign icon only after an installation; a figure that touches the edge looks cut.
"""

import importlib.util
import io
import json
import struct
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parents[3]
ICONS = ROOT / "packaging" / "icons"
TAURI = ROOT / "packaging" / "desktop" / "src-tauri"
WHEEL_ICONS = ROOT / "src" / "kohakuterrarium" / "app_icons"
WEB = ROOT / "src" / "kohakuterrarium-frontend" / "public"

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
            assert _border(picture) >= picture.width // 32, path.name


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


def test_a_launcher_mask_of_android_cuts_no_antler():
    for path in WHEEL_ICONS.glob("app-adaptive-*.png"):
        alpha = Image.open(path).getchannel("A")
        side, safe = alpha.width, alpha.width * 33 / 108 + 1
        assert path.stem.endswith(f"-{side}")
        for at, value in enumerate(alpha.tobytes()[: side * side // 2]):
            across, down = at % side - side / 2, at // side - side / 2
            assert value < 128 or across**2 + down**2 <= safe**2, path.name


def test_the_files_are_what_the_script_makes_of_the_pictures():
    spec = importlib.util.spec_from_file_location("make_icons", ICONS / "make_icons.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    made = script.icon_files()
    assert WEB / "favicon.ico" in made
    for path, content in made.items():
        assert path.is_file(), path
        new = Image.open(io.BytesIO(content)).convert("RGBA")
        kept = Image.open(path).convert("RGBA")
        assert new.size == kept.size, path
        # Another version of the picture library may round differently.
        assert max(ImageStat.Stat(ImageChops.difference(new, kept)).mean) < 2, path
    folders = {path.parent for path in made} - {WEB, ROOT / "docs" / "docs-assets"}
    present = {
        path
        for folder in folders
        for path in folder.iterdir()
        if path.suffix in {".png", ".ico", ".icns"}
    }
    assert present == {path for path in made if path.parent in folders}
