"""Provide route-independent workspace browsing and file operations.

Every public coroutine runs its filesystem work on a worker thread.
"""

import asyncio
import mimetypes
import os
import shutil
import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException

from kohakuterrarium.studio.attach.workspace.roots import BrowseRoots
from kohakuterrarium.utils.file.path import coerce_fs_path

MAX_UPLOAD_BYTES = 512 * 1024 * 1024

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


def _validate_path(path_str: str) -> Path:
    """Resolve a filesystem path or raise an HTTP-friendly validation error."""
    try:
        return coerce_fs_path(path_str).resolve()
    except (ValueError, OSError) as e:
        raise HTTPException(400, f"Invalid path: {e}")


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
    return [root_entry(root) for root in roots]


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
    root_path = _validate_path(root)
    if not root_path.is_dir():
        raise HTTPException(400, f"Not a directory: {root}")
    if depth < 1:
        depth = 1
    return _build_tree(root_path, depth)


def _browse_directory(path: str) -> dict:
    """Describe a directory, its parent and its visible child directories."""
    current = _validate_path(path)
    if not current.exists():
        raise HTTPException(404, f"Not found: {path}")
    if not current.is_dir():
        raise HTTPException(400, f"Not a directory: {path}")
    directories = []
    try:
        for entry in sorted(current.iterdir(), key=lambda e: e.name.lower()):
            if not entry.is_dir() or _should_skip(entry.name):
                continue
            directories.append(_dir_entry(entry))
    except PermissionError:
        directories = []
    return {
        "current": _dir_entry(current),
        "parent": _parent_directory(current),
        "directories": directories,
    }


def _read_file_raw_sync(path: str) -> tuple[bytes, str]:
    """Read a file's bytes and guess its media type for direct serving.

    This is how a browser loads a ``file://`` media reference a tool result
    carries; the path policy is the same as :func:`read_file`.
    """
    file_path = _validate_path(path)
    if not file_path.exists():
        raise HTTPException(404, f"File not found: {path}")
    if not file_path.is_file():
        raise HTTPException(400, f"Not a file: {path}")
    try:
        data = file_path.read_bytes()
    except PermissionError:
        raise HTTPException(400, f"Permission denied: {path}")
    except OSError as e:
        raise HTTPException(500, f"Read error: {e}")
    mime, _ = mimetypes.guess_type(file_path.name)
    return data, mime or "application/octet-stream"


def _read_file_sync(path: str):
    """Read a UTF-8 text file with size, modification time, and language metadata."""
    file_path = _validate_path(path)
    if not file_path.exists():
        raise HTTPException(404, f"File not found: {path}")
    if not file_path.is_file():
        raise HTTPException(400, f"Not a file: {path}")

    try:
        stat = file_path.stat()
        content = file_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise HTTPException(400, f"Cannot read binary file: {path}")
    except PermissionError:
        raise HTTPException(400, f"Permission denied: {path}")
    except OSError as e:
        raise HTTPException(500, f"Read error: {e}")

    modified = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()
    return {
        "path": str(file_path),
        "content": content,
        "size": stat.st_size,
        "modified": modified,
        "language": detect_language(file_path),
    }


def _write_file_sync(path: str, content: str):
    """Write UTF-8 text, creating missing parent directories."""
    file_path = _validate_path(path)

    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
        size = file_path.stat().st_size
    except PermissionError:
        raise HTTPException(400, f"Permission denied: {path}")
    except OSError as e:
        raise HTTPException(500, f"Write error: {e}")

    return {"success": True, "size": size}


def _rename_file_sync(old_path: str, new_path: str):
    """Move a file or directory without overwriting an existing destination."""
    old = _validate_path(old_path)
    new = _validate_path(new_path)

    if not old.exists():
        raise HTTPException(404, f"Source not found: {old_path}")
    if new.exists():
        raise HTTPException(400, f"Destination already exists: {new_path}")

    try:
        new.parent.mkdir(parents=True, exist_ok=True)
        old.rename(new)
    except PermissionError:
        raise HTTPException(400, "Permission denied")
    except OSError as e:
        raise HTTPException(500, f"Rename error: {e}")

    return {"success": True}


def _delete_file_sync(path: str):
    """Delete a file or directory tree."""
    target = _validate_path(path)

    if not target.exists():
        raise HTTPException(404, f"Not found: {path}")

    try:
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
    except PermissionError:
        raise HTTPException(400, f"Permission denied: {path}")
    except OSError as e:
        raise HTTPException(500, f"Delete error: {e}")

    return {"success": True}


def _make_directory_sync(path: str):
    """Create a new directory and any missing parents."""
    dir_path = _validate_path(path)

    if dir_path.exists():
        raise HTTPException(400, f"Already exists: {path}")

    try:
        dir_path.mkdir(parents=True, exist_ok=True)
    except PermissionError:
        raise HTTPException(400, f"Permission denied: {path}")
    except OSError as e:
        raise HTTPException(500, f"Mkdir error: {e}")

    return {"success": True}


async def get_file_tree(root: str, depth: int = 1):
    """Return a lazily expandable tree rooted at an existing directory."""
    return await asyncio.to_thread(_get_file_tree_sync, root, depth)


async def browse_directories(path: str | None = None):
    """List visible child directories plus platform roots and parent navigation.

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
        }

    listing = await asyncio.to_thread(_browse_directory, path)
    return {
        "current": listing["current"],
        "parent": listing["parent"],
        "roots": _root_entries(_browse_roots.known()),
        "directories": listing["directories"],
    }


async def read_file_raw(path: str) -> tuple[bytes, str]:
    """Read a file's bytes and guess its media type for direct serving."""
    return await asyncio.to_thread(_read_file_raw_sync, path)


async def read_file(path: str):
    """Read a UTF-8 text file with size, modification time, and language metadata."""
    return await asyncio.to_thread(_read_file_sync, path)


async def write_file(path: str, content: str):
    """Write UTF-8 text, creating missing parent directories."""
    return await asyncio.to_thread(_write_file_sync, path, content)


async def rename_file(old_path: str, new_path: str):
    """Move a file or directory without overwriting an existing destination."""
    return await asyncio.to_thread(_rename_file_sync, old_path, new_path)


async def delete_file(path: str):
    """Delete a file or directory tree."""
    return await asyncio.to_thread(_delete_file_sync, path)


async def make_directory(path: str):
    """Create a new directory and any missing parents."""
    return await asyncio.to_thread(_make_directory_sync, path)


async def upload_file(
    path: str,
    chunks: AsyncIterator[bytes],
    *,
    replace: bool = False,
    any_size: bool = False,
) -> dict:
    """Save bytes as they arrive; the file appears once it is complete."""
    target = _validate_path(path)
    if target.is_dir() or (target.exists() and not replace):
        raise HTTPException(409, f"Already exists: {path}")
    partial = target.with_name(f".{uuid.uuid4().hex}.upload")
    size = 0
    try:
        await asyncio.to_thread(target.parent.mkdir, parents=True, exist_ok=True)
        with await asyncio.to_thread(partial.open, "xb") as out:
            async for chunk in chunks:
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES and not any_size:
                    limit = MAX_UPLOAD_BYTES // (1024 * 1024)
                    raise HTTPException(413, f"A file may have at most {limit} MB")
                await asyncio.to_thread(out.write, chunk)
        await asyncio.to_thread(os.replace, partial, target)
    except PermissionError:
        raise HTTPException(400, f"Permission denied: {path}")
    except OSError as e:
        raise HTTPException(500, f"Upload error: {e}")
    finally:
        partial.unlink(missing_ok=True)
    return {"success": True, "size": size}
