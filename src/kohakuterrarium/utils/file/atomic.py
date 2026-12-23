"""Replace a file as a whole, so that a reader or a crash never meets half of it."""

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

PATIENCE = 10


def write_atomic(path: Path, data: bytes) -> None:
    """Replace ``path`` with ``data`` (requires blocking)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(
        dir=str(path.parent), prefix=path.name + ".", suffix=".kt-tmp"
    )
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        _replace(name, path)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def _replace(source: str, target: Path) -> None:
    """Rename over ``target``; Windows refuses for a moment while somebody reads it."""
    for _ in range(PATIENCE):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            time.sleep(0.02)
    os.replace(source, target)


def write_json(path: Path, value: Any) -> None:
    """Replace ``path`` with ``value`` as readable JSON (requires blocking)."""
    text = json.dumps(value, ensure_ascii=False, indent=2)
    write_atomic(path, text.encode("utf-8"))


def read_json(path: Path) -> Any:
    """The JSON of ``path``; ``None`` when it is missing or cannot be read."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


__all__ = ["read_json", "write_atomic", "write_json"]
