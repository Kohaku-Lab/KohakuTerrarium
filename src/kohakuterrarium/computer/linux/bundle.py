"""The files a Linux desktop needs from KohakuTerrarium, as tar archives."""

import hashlib
import io
import tarfile
from pathlib import Path

LINUX = Path(__file__).parent
SYSTEM = LINUX / "system"
IMAGE_FILES = (
    *("Dockerfile", "packages.sh", "reader.sh", "desktop.sh", "hand.sh", "tint2rc"),
)
PROGRAM_FILES = ("packages.sh", "reader.sh")
WSL_FILES = (*PROGRAM_FILES, "desktop.sh", "hand.sh", "tint2rc", "desk.sh")
HAND_PACKAGE = "kohakuterrarium/computer/linux/hand"
PACKAGE = Path(__file__).parents[2]
# What the hand uses beside its own folder.
BESIDE = {
    "computer/shared": (
        "files.py",
        "picture.py",
        "quality.py",
        "reader.py",
        "signs.py",
    ),
    "computer/sound": ("live.py", "takes.py"),
    "screen": ("effect.py",),
}


def image_files() -> dict[str, bytes]:
    """The recipe of the desktop and the scripts it copies, with Unix line ends."""
    return {name: _text(SYSTEM / name) for name in IMAGE_FILES}


def image_version() -> str:
    """A short name of the recipe that changes with any of its files."""
    return version_of(image_files())


def packages_version() -> str:
    """A short name of the list of programs a desktop needs."""
    return version_of({name: _text(SYSTEM / name) for name in PROGRAM_FILES})


def wsl_files() -> dict[str, bytes]:
    """What a WSL distribution gets below ``/opt``: the scripts and the hand."""
    scripts = {f"kt-system/{name}": _text(SYSTEM / name) for name in WSL_FILES}
    return scripts | {f"kt/{name}": data for name, data in hand_files().items()}


def version_of(files: dict[str, bytes]) -> str:
    whole = hashlib.sha256()
    for name, data in sorted(files.items()):
        whole.update(name.encode() + b"\0" + data + b"\0")
    return whole.hexdigest()[:12]


def hand_files() -> dict[str, bytes]:
    """The program beside the screen, at the import path it has here."""
    files = {
        f"{HAND_PACKAGE}/{path.name}": _text(path)
        for path in sorted((LINUX / "hand").glob("*.py"))
    }
    for beside, names in BESIDE.items():
        for name in names:
            files[f"kohakuterrarium/{beside}/{name}"] = _text(PACKAGE / beside / name)
    packages = [f"kohakuterrarium/{one}" for one in BESIDE]
    for folder in (HAND_PACKAGE.rpartition("/")[0], *packages):
        while folder:
            files[f"{folder}/__init__.py"] = b""
            folder = folder.rpartition("/")[0]
    return files


def packed(files: dict[str, bytes]) -> bytes:
    """``files`` as an uncompressed tar archive that everybody may read."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as archive:
        for name, data in files.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            entry.mode = 0o755
            archive.addfile(entry, io.BytesIO(data))
    return out.getvalue()


def _text(path: Path) -> bytes:
    return path.read_bytes().replace(b"\r\n", b"\n")
