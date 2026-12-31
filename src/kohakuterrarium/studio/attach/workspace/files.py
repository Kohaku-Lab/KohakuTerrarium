"""Provide route-independent workspace browsing and file operations.

Every public coroutine runs its filesystem work on a worker thread.
"""

import asyncio
import os
import shutil
import uuid
from collections.abc import AsyncIterator, Callable, Iterable
from datetime import datetime, timezone
from pathlib import Path

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.studio.attach.workspace.roots import BrowseRoots
from kohakuterrarium.utils.file.atomic import (
    move_to,
    open_to_read,
    patiently,
    replace_file,
    write_user_file,
)
from kohakuterrarium.utils.file.computer import (
    BAD_NAME,
    DENIED,
    FULL,
    GONE,
    HELD,
    NO_DRIVE,
    READ_ONLY,
    TOO_LONG,
    UNSEEN,
    computer_refusal,
)
from kohakuterrarium.utils.file.path import (
    coerce_fs_path,
    is_link,
    named_entry,
    real_path,
)
from kohakuterrarium.utils.file.look import file_tag
from kohakuterrarium.utils.file.text.form import CRLF, LF, TextForm, newline_of

# The code of an error of this module for that of what the computer refused.
_REFUSALS = {
    FULL: "no_space",
    DENIED: "denied",
    HELD: "denied",
    READ_ONLY: "denied",
    GONE: "missing",
    NO_DRIVE: "missing",
    TOO_LONG: "invalid",
    BAD_NAME: "invalid",
    UNSEEN: "invalid",
}

# Editor language IDs are derived from lowercase filename extensions.
_EXT_LANG: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".json": "json",
    ".md": "markdown",
    ".vue": "vue",
    ".html": "html",
    ".htm": "html",
    ".css": "css",
    ".scss": "scss",
    ".less": "less",
    ".toml": "toml",
    ".sh": "shell",
    ".bash": "shell",
    ".zsh": "shell",
    ".rs": "rust",
    ".go": "go",
    ".java": "java",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".rb": "ruby",
    ".php": "php",
    ".sql": "sql",
    ".xml": "xml",
    ".svg": "xml",
    ".ini": "ini",
    ".cfg": "ini",
    ".txt": "plaintext",
    ".log": "plaintext",
    ".env": "dotenv",
    ".dockerfile": "dockerfile",
    ".r": "r",
    ".lua": "lua",
    ".swift": "swift",
    ".kt": "kotlin",
    ".scala": "scala",
    ".zig": "zig",
}

# Generated and dependency directories are hidden from workspace navigation.
_SKIP_NAMES: set[str] = {
    "__pycache__",
    ".git",
    "node_modules",
    ".venv",
    "venv",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
    ".tox",
    ".eggs",
}

_browse_roots = BrowseRoots()


def _validate_path(path_str: str, *, entry: bool = False) -> Path:
    """Resolve a filesystem path; with ``entry`` a link at its end is not followed."""
    try:
        path = coerce_fs_path(path_str)
        return named_entry(path) if entry else path.resolve()
    except (ValueError, OSError, RuntimeError) as e:
        raise WorkspaceFileError("invalid", f"Invalid path: {e}") from None


def folder_of_link(path: str) -> str | None:
    """The folder of the link that ``path`` names; ``None`` when it is no link.

    Deleting or moving a link changes that folder, not what the link leads to.
    """
    entry = _validate_path(path, entry=True)
    return str(entry.parent) if is_link(entry) else None


def _existing_file(path: str) -> Path:
    found = _validate_path(path)
    if not found.exists():
        raise WorkspaceFileError("missing", f"File not found: {path}")
    if not found.is_file():
        raise WorkspaceFileError("directory", f"Not a file: {path}")
    return found


def require_within(path: str | Path, folder: str | Path) -> None:
    """Refuse a ``path`` that leads out of ``folder``, by a link too."""
    if not real_path(path).is_relative_to(real_path(folder)):
        raise WorkspaceFileError(
            "outside", f"{path} is outside the folder of the page."
        )


def existing_folder(path: str) -> Path:
    found = _validate_path(path)
    if not found.exists():
        raise WorkspaceFileError("missing", f"Not found: {path}")
    if not found.is_dir():
        raise WorkspaceFileError("not_a_folder", f"Not a directory: {path}")
    return found


def _failure(what: str, path: str, error: OSError) -> WorkspaceFileError:
    """The readable form of an error of the file system."""
    if refusal := computer_refusal(error, path):
        code = _REFUSALS.get(refusal.code, "refused")
        return WorkspaceFileError(code, str(refusal))
    return WorkspaceFileError("failed", f"{what} error: {error}")


def _parent_directory(path: Path) -> str | None:
    parent = path.parent
    if parent == path:
        return None
    return str(parent)


def _should_skip(name: str) -> bool:
    """Return whether a workspace entry is intentionally hidden."""
    if name in _SKIP_NAMES:
        return True
    if name.endswith(".egg-info"):
        return True
    return False


def _dir_entry(path: Path) -> dict:
    return {
        "name": path.name or str(path),
        "path": str(path),
        "type": "directory" if path.is_dir() else "file",
    }


def root_entry(root: Path) -> dict:
    """Describe a folder to start browsing at, without touching it."""
    return {"name": root.name or str(root), "path": str(root), "type": "directory"}


def _root_entries(roots: list[Path]) -> list[dict]:
    """The home folder, then ``roots``."""
    home = Path.home()
    return [root_entry(root) for root in dict.fromkeys((home, *roots))]


def _has_visible_children(path: Path) -> bool:
    """Return whether a directory has a visible child without building its subtree."""
    try:
        for entry in path.iterdir():
            if not _should_skip(entry.name):
                return True
    except (PermissionError, OSError):
        return False
    return False


def _build_tree(path: Path, depth: int) -> dict:
    """Build a tree node to the requested depth.

    Directory nodes always advertise ``has_children`` for collapsed rendering.
    ``depth <= 0`` omits ``children`` so clients can fetch that branch lazily.
    """
    node = _dir_entry(path)

    if path.is_file():
        try:
            node["size"] = path.stat().st_size
        except OSError:
            node["size"] = 0
        return node

    # Collapsed directories still need enough state to render an expand control.
    node["has_children"] = _has_visible_children(path)

    if depth <= 0:
        return node

    children = []
    try:
        entries = sorted(path.iterdir(), key=lambda e: (not e.is_dir(), e.name.lower()))
    except PermissionError:
        node["children"] = []
        return node

    for entry in entries:
        if _should_skip(entry.name):
            continue
        children.append(_build_tree(entry, depth - 1))

    node["children"] = children
    return node


def detect_language(path: Path) -> str:
    """Return the editor language ID inferred from the filename."""
    # Extensionless build files require exact-name handling.
    name_lower = path.name.lower()
    if name_lower == "dockerfile":
        return "dockerfile"
    if name_lower == "makefile":
        return "makefile"
    if name_lower in ("cmakelists.txt",):
        return "cmake"

    ext = path.suffix.lower()
    return _EXT_LANG.get(ext, "plaintext")


def _get_file_tree_sync(root: str, depth: int = 1):
    """Return a lazily expandable tree rooted at an existing directory.

    The default includes immediate children. Callers may request deeper traversal,
    and every directory reports whether a visible child exists.
    """
    return _build_tree(existing_folder(root), max(depth, 1))


def _browse_directory(path: str) -> dict:
    """Describe a directory, its parent, its visible child directories and how many
    visible files it has."""
    current = existing_folder(path)
    directories, files = [], 0
    try:
        for entry in sorted(current.iterdir(), key=lambda e: e.name.lower()):
            if _should_skip(entry.name):
                continue
            if entry.is_dir():
                directories.append(_dir_entry(entry))
            else:
                files += 1
    except PermissionError:
        directories, files = [], 0
    return {
        "current": _dir_entry(current),
        "parent": _parent_directory(current),
        "directories": directories,
        "files": files,
    }


def _read_file_sync(path: str):
    """Read a UTF-8 text file with size, modification time, and language metadata."""
    file_path = _existing_file(path)
    try:
        stat = file_path.stat()
        with open_to_read(file_path, encoding="utf-8") as file:
            content = file.read()
    except UnicodeDecodeError:
        raise WorkspaceFileError("binary", f"Cannot read binary file: {path}") from None
    except OSError as e:
        raise _failure("Read", path, e) from None

    modified = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()
    return {
        "path": str(file_path),
        "content": content,
        "size": stat.st_size,
        "modified": modified,
        "tag": file_tag(stat.st_mtime_ns, stat.st_size),
        "language": detect_language(file_path),
    }


def _write_file_sync(path: str, content: str):
    """Write UTF-8 text, creating missing parent directories.

    A file that is there keeps its line endings.
    """
    file_path = _validate_path(path)

    try:
        newline = _line_ending(file_path, content)
        write_user_file(file_path, TextForm(newline=newline).to_bytes(content))
        size = file_path.stat().st_size
    except OSError as e:
        raise _failure("Write", path, e) from None

    return {"success": True, "size": size}


def _line_ending(path: Path, content: str) -> str:
    """How the lines end in the file at ``path``, or in ``content`` without one."""
    if CRLF in content or not path.is_file():
        return LF
    with open_to_read(path) as file:
        return newline_of(file.readline().decode("utf-8", "replace"))


def _rename_file_sync(old_path: str, new_path: str):
    """Move a file, directory or link without overwriting an existing destination."""
    old = _validate_path(old_path, entry=True)
    new = _validate_path(new_path, entry=True)

    if not os.path.lexists(old):
        raise WorkspaceFileError("missing", f"Source not found: {old_path}")
    if os.path.lexists(new) and not _is_same_name(old, new):
        raise WorkspaceFileError("exists", f"Destination already exists: {new_path}")

    try:
        new.parent.mkdir(parents=True, exist_ok=True)
        move_to(old, new)
    except OSError as e:
        raise _failure("Rename", old_path, e) from None

    return {"success": True}


def _is_same_name(old: Path, new: Path) -> bool:
    """Whether both name one entry, in upper or lower case, on a disk that folds case."""
    if old.parent != new.parent or old.name.casefold() != new.name.casefold():
        return False
    return os.path.samestat(os.lstat(old), os.lstat(new))


def _delete_file_sync(path: str):
    """Delete a file, a directory tree, or a link and not what it leads to."""
    target = _validate_path(path, entry=True)

    if not os.path.lexists(target):
        raise WorkspaceFileError("missing", f"Not found: {path}")

    try:
        if target.is_dir() and not is_link(target):
            patiently(lambda: shutil.rmtree(target))
        else:
            patiently(target.unlink)
    except OSError as e:
        raise _failure("Delete", e.filename or path, e) from None

    return {"success": True}


def _make_directory_sync(path: str):
    """Create a new directory and any missing parents."""
    dir_path = _validate_path(path)

    if dir_path.exists():
        raise WorkspaceFileError("exists", f"Already exists: {path}")

    try:
        dir_path.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise _failure("Mkdir", path, e) from None

    return {"success": True}


def _free_space_sync(path: str) -> dict:
    place = _validate_path(path)
    while not place.is_dir() and place != place.parent:
        place = place.parent
    try:
        return {"free": shutil.disk_usage(place).free}
    except OSError as e:
        raise _failure("Read", path, e) from None


async def free_space(path: str) -> dict:
    """The free bytes of the disk that holds ``path`` or would hold it."""
    return await asyncio.to_thread(_free_space_sync, path)


async def get_file_tree(root: str, depth: int = 1):
    """Return a lazily expandable tree rooted at an existing directory."""
    return await asyncio.to_thread(_get_file_tree_sync, root, depth)


async def browse_directories(path: str | None = None):
    """List visible child directories, with where to begin and the parent, and count
    the visible ``files``.

    Only a listing of the roots themselves looks at every drive; the roots next
    to a directory's children come from earlier looks.
    """
    if not path:
        roots = await _browse_roots.refresh()
        return {
            "current": None,
            "parent": None,
            "roots": _root_entries(roots),
            "directories": [],
            "files": 0,
        }

    listing = await asyncio.to_thread(_browse_directory, path)
    return {
        "current": listing["current"],
        "parent": listing["parent"],
        "roots": _root_entries(_browse_roots.known()),
        "directories": listing["directories"],
        "files": listing["files"],
    }


async def browse_open_folders(
    path: str | None, folders: Iterable[Path], refuses: Callable[[str], bool]
) -> dict:
    """:func:`browse_directories` for someone who may use ``folders`` alone.

    They are the roots, and there is no way above them.
    """
    listing = {"current": None, "parent": None, "directories": [], "files": 0}
    if path:
        listing = await browse_directories(path)

    def keep_open() -> dict:
        listing["roots"] = [root_entry(folder) for folder in folders]
        if listing["parent"] and refuses(listing["parent"]):
            listing["parent"] = None
        return listing

    return await asyncio.to_thread(keep_open)


async def find_file(path: str, within: str | None = None) -> Path:
    """The existing file that ``path`` names; it has to lie ``within`` a folder, if named."""
    found = await asyncio.to_thread(_existing_file, path)
    if within is not None:
        await asyncio.to_thread(require_within, found, within)
    return found


async def read_file(path: str):
    """Read a UTF-8 text file with size, modification time, and language metadata."""
    return await asyncio.to_thread(_read_file_sync, path)


async def write_file(path: str, content: str):
    """Write UTF-8 text, creating missing parent directories."""
    return await asyncio.to_thread(_write_file_sync, path, content)


async def rename_file(old_path: str, new_path: str):
    """Move a file, directory or link without overwriting an existing destination."""
    return await asyncio.to_thread(_rename_file_sync, old_path, new_path)


async def delete_file(path: str):
    """Delete a file, a directory tree, or a link and not what it leads to."""
    return await asyncio.to_thread(_delete_file_sync, path)


async def make_directory(path: str):
    """Create a new directory and any missing parents."""
    return await asyncio.to_thread(_make_directory_sync, path)


def _upload_target(path: str, replace: bool) -> Path:
    target = _validate_path(path)
    if target.is_dir() or (target.exists() and not replace):
        raise WorkspaceFileError("exists", f"Already exists: {path}")
    return target


async def upload_file(
    path: str, chunks: AsyncIterator[bytes], *, replace: bool = False
) -> dict:
    """Save bytes as they arrive; the file appears once it is complete."""
    target = await asyncio.to_thread(_upload_target, path, replace)
    partial = target.with_name(f".{uuid.uuid4().hex}.upload")
    size = 0
    try:
        await asyncio.to_thread(target.parent.mkdir, parents=True, exist_ok=True)
        out = await asyncio.to_thread(partial.open, "xb")
    except OSError as e:
        raise _failure("Upload", path, e) from None
    try:
        with out:
            async for chunk in chunks:
                size += len(chunk)
                await asyncio.to_thread(out.write, chunk)
        await asyncio.to_thread(replace_file, partial, target)
    except OSError as e:
        raise _failure("Upload", path, e) from None
    finally:
        await asyncio.to_thread(partial.unlink, missing_ok=True)
    return {"success": True, "size": size}
