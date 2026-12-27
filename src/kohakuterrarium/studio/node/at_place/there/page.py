"""The files of this place as the page asks for them."""

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.hypha.there.calls import folder_here
from kohakuterrarium.hypha.there.files import take_place
from kohakuterrarium.studio.attach.workspace import files
from kohakuterrarium.studio.attach.workspace.names import find_files
from kohakuterrarium.utils.file.atomic import open_to_read
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.media_types import media_type

MAX_TEXT_BYTES = 2 * 1024 * 1024
MOST_PART = 1024 * 1024
_UNSAFE_NAME = re.compile(r'[<>:"|?*\x00-\x1f]')

tree = files.get_file_tree
browse = files.browse_directories
find = find_files
read = files.read_file
write = files.write_file
rename = files.rename_file
delete = files.delete_file
mkdir = files.make_directory
space = files.free_space


def _named(folder: str, path: str) -> Path:
    """The regular file that a text of the conversation names."""
    base = folder_here(folder)
    found = coerce_fs_path(path.strip()).expanduser()
    found = (found if found.is_absolute() else base / found).resolve()
    if found.is_dir():
        raise WorkspaceFileError("directory", f"{path} is a folder.")
    if not found.is_file():
        raise WorkspaceFileError("missing", f"{path} does not exist.")
    return found


def named(folder: str, path: str, limit: int | None) -> dict[str, Any]:
    """The full path, size and type of a file that the conversation names."""
    found = _named(folder, path)
    size = found.stat().st_size
    if limit is not None and size > limit:
        raise WorkspaceFileError("too_large", f"{path} is too large.")
    return {"path": str(found), "size": size, "type": media_type(found)}


def is_folder(folder: str, path: str) -> dict[str, Any]:
    """The full path of a folder that the user named, and whether it is there."""
    found = (folder_here(folder) / Path(path).expanduser()).resolve()
    return {"path": str(found), "exists": found.is_dir()}


def text(folder: str, path: str) -> dict[str, Any]:
    """A text that the conversation names, as a view shows it."""
    found = _named(folder, path)
    if found.stat().st_size > MAX_TEXT_BYTES:
        raise WorkspaceFileError("too_large", f"{path} is too large to show.")
    data = found.read_bytes()
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        content = None
    if content is None or "\0" in content:
        raise WorkspaceFileError("binary", f"{path} is not a text file.")
    changed = datetime.fromtimestamp(found.stat().st_mtime, tz=timezone.utc)
    return {
        "path": str(found),
        "content": content,
        "size": len(data),
        "modified": changed.isoformat(),
        "language": files.detect_language(found),
    }


def part(path: str, offset: int, size: int, folder: str = "") -> dict[str, Any]:
    """Some bytes of a file, and what tells whether it changed meanwhile."""
    found = _named(folder, path)
    try:
        with open_to_read(found) as file:
            file.seek(offset)
            data = file.read(min(size, MOST_PART))
            stat = found.stat()
    except OSError:
        raise WorkspaceFileError("denied", f"Cannot read {path}") from None
    return {
        "data": data,
        "size": stat.st_size,
        "modified": stat.st_mtime_ns,
        "type": media_type(found),
    }


def new_name(folder: str, inside: str, name: str) -> str:
    """A path in ``inside`` of the working folder that no file has yet."""
    base = folder_here(folder)
    target = (base / (inside or ".")).resolve()
    if not target.is_relative_to(base):
        raise WorkspaceFileError("outside", f"{inside} is outside the working folder.")
    plain = _UNSAFE_NAME.sub("_", Path(name.replace("\\", "/")).name).strip(" .")
    stem = Path(plain or "attachment").stem[:100]
    suffix, number = Path(plain).suffix[:20], 1
    while (
        path := target / f"{stem}{'' if number == 1 else f'-{number}'}{suffix}"
    ).exists():
        number += 1
    return str(path)


def take(path: str, at: int, last: bool, replace: bool, data: bytes) -> None:
    """Take in a piece of an upload; the file appears once it is whole."""
    target = Path(path)
    if at == 0 and (target.is_dir() or (target.exists() and not replace)):
        raise WorkspaceFileError("exists", f"Already exists: {path}")
    partial = target.with_name(f".{target.name}.upload")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with partial.open("r+b" if at else "wb") as file:
            file.seek(at)
            file.write(data)
        if last:
            take_place(partial, target)
    except OSError as error:
        raise WorkspaceFileError("denied", f"Upload of {path}: {error}") from None


def drop(path: str) -> None:
    """Forget an upload that broke off."""
    target = Path(path)
    target.with_name(f".{target.name}.upload").unlink(missing_ok=True)


__all__ = [
    "browse",
    "delete",
    "drop",
    "find",
    "is_folder",
    "mkdir",
    "named",
    "new_name",
    "part",
    "read",
    "rename",
    "space",
    "take",
    "text",
    "tree",
    "write",
]
