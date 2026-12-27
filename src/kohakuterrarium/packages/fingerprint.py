"""Whether the files of an installed package are still those it came with."""

import hashlib
from collections.abc import Iterator
from pathlib import Path

# KT's own record inside an installed package; no part of it.
INFO_NAME = ".kt_install_info.json"


def _files(root: Path, *left_out: str) -> Iterator[tuple[str, str]]:
    """Name and digest of each file, without KT's record and what running it leaves."""
    left_out = ("__pycache__", *left_out)
    for path in sorted(root.rglob("*")):
        inside = path.relative_to(root)
        if path.name == INFO_NAME or any(part in left_out for part in inside.parts):
            continue
        if path.is_file():
            yield inside.as_posix(), digest(path)


def digest(file: Path) -> str:
    return hashlib.sha256(file.read_bytes()).hexdigest()


def is_same_text(file: Path, known: str) -> bool:
    """Whether ``known`` is the digest of ``file``, whatever ends its lines.

    A clone that git made on Windows and a copy of the same version differ in that.
    """
    held = file.read_bytes()
    unix = held.replace(b"\r\n", b"\n")
    ways = (held, unix, unix.replace(b"\n", b"\r\n"))
    return known in {hashlib.sha256(way).hexdigest() for way in ways}


def fingerprint(root: Path) -> str:
    """Names and contents of the files of a package, without what running it leaves there."""
    found = hashlib.sha256()
    for name, content in _files(root):
        found.update(f"{name}\n{content}\n".encode())
    return found.hexdigest()


def file_digests(root: Path) -> dict[str, str]:
    """The digest of each file of a package, without git's own."""
    return dict(_files(root, ".git"))


def code_digests(root: Path) -> dict[str, str]:
    """The digest of each Python file of a package."""
    return {
        inside.as_posix(): digest(path)
        for path in sorted(root.rglob("*.py"))
        if ".git" not in (inside := path.relative_to(root)).parts and path.is_file()
    }


__all__ = [
    "INFO_NAME",
    "code_digests",
    "digest",
    "file_digests",
    "fingerprint",
    "is_same_text",
]
