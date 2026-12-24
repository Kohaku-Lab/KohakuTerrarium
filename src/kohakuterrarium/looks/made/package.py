"""Reads the pictures out of a zip file that nobody has checked (requires blocking).

Nothing is unpacked to disk, and of the names in it only the known ones are used.
"""

import io
import struct
import zipfile
from pathlib import PurePosixPath

from kohakuterrarium.looks.made.faults import LookFault
from kohakuterrarium.looks.made.limits import (
    FILE_NAMES,
    PACKAGE_BYTES,
    PACKAGE_FILES,
    PICTURE_BYTES,
)

_PART_OF = {name: part for part, names in FILE_NAMES.items() for name in names}
_ENDINGS = (".png", ".apng", ".webp", ".gif")
_LIVE2D = (".moc3", ".model3.json", ".moc")
# The most a name and its facts take in the list of a zip file.
_LISTED_BYTES = PACKAGE_FILES * 1024
_END = b"PK\x05\x06"
_END_64 = b"PK\x06\x07"
_END_SIZE = 22
_LOCATOR_SIZE = 20
_LONGEST_NOTE = 0xFFFF


def read_package(
    content: bytes,
) -> tuple[dict[str, tuple[str, bytes | LookFault]], list[str]]:
    """Every known picture by its part, as its file name and bytes, and the names left over.

    Raises :class:`LookFault` when the package as a whole is of no use.
    """
    if len(content) > PACKAGE_BYTES:
        raise LookFault("zip_heavy")
    _check_list(content)
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as package:
            files = [one for one in package.infolist() if not _is_hidden(one)]
            if len(files) > PACKAGE_FILES:
                raise LookFault("zip_files")
            found: dict[str, tuple[str, bytes | LookFault]] = {}
            unused = []
            for file in files:
                path = PurePosixPath(file.filename)
                part = _PART_OF.get(path.stem.lower())
                if path.suffix.lower() not in _ENDINGS or part is None or part in found:
                    unused.append(path.name)
                else:
                    found[part] = (path.name, _content(package, file))
    except (zipfile.BadZipFile, NotImplementedError, OSError, ValueError) as exc:
        raise LookFault("zip_broken") from exc
    if not found:
        live2d = any(name.lower().endswith(_LIVE2D) for name in unused)
        raise LookFault("live2d" if live2d else "nothing_known")
    return found, unused


def _check_list(content: bytes) -> None:
    """Refuse a zip file whose list of files alone would fill the memory."""
    start = max(0, len(content) - _END_SIZE - _LONGEST_NOTE)
    end = content.rfind(_END, start)
    if end < 0 or len(content) < end + _END_SIZE:
        raise LookFault("zip_broken")
    (listed,) = struct.unpack_from("<L", content, end + 12)
    long_form = content[max(0, end - _LOCATOR_SIZE) : end].startswith(_END_64)
    if long_form or listed > _LISTED_BYTES:
        raise LookFault("zip_files")


def _is_hidden(file: zipfile.ZipInfo) -> bool:
    """Folders, and what a computer adds by itself."""
    steps = PurePosixPath(file.filename).parts
    return (
        file.is_dir()
        or not steps
        or "__MACOSX" in steps
        or steps[-1].startswith(".")
        or steps[-1].lower() in ("thumbs.db", "desktop.ini")
    )


def _content(package: zipfile.ZipFile, file: zipfile.ZipInfo) -> bytes | LookFault:
    """The bytes of one file, never more than a picture may have."""
    if file.flag_bits & 0x1:
        raise LookFault("zip_locked")
    if file.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise LookFault("zip_broken")
    try:
        with package.open(file) as picture:
            content = picture.read(PICTURE_BYTES + 1)
    except (zipfile.BadZipFile, OSError, EOFError, ValueError):
        return LookFault("broken")
    except RuntimeError as exc:
        raise LookFault("zip_locked") from exc
    except Exception as exc:  # noqa: BLE001 - zlib.error and its kind
        raise LookFault("zip_broken") from exc
    return LookFault("heavy") if len(content) > PICTURE_BYTES else content


__all__ = ["read_package"]
