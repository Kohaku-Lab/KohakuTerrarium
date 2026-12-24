"""Whether the files of an installed package are still those it came with."""

import hashlib
from pathlib import Path

# KT's own record inside an installed package; no part of it.
INFO_NAME = ".kt_install_info.json"


def fingerprint(root: Path) -> str:
    """Names and contents of the files of a package, without what running it leaves there."""
    found = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        inside = path.relative_to(root)
        if path.name == INFO_NAME or "__pycache__" in inside.parts:
            continue
        if path.is_file():
            content = hashlib.sha256(path.read_bytes()).hexdigest()
            found.update(f"{inside.as_posix()}\n{content}\n".encode())
    return found.hexdigest()


__all__ = ["INFO_NAME", "fingerprint"]
