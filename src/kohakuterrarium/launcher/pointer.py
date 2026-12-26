"""The pointer that names the installed release to launch, and the one the user left."""

import datetime as _dt
import json
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.launcher.listing import list_version
from kohakuterrarium.launcher.paths import active_pointer_path, left_pointer_path


@dataclass
class ActivePointer:
    """Identify an installed release selected by an active pointer."""

    version: str
    build_id: str
    installed_at: str


def read_active_pointer() -> ActivePointer | None:
    """Return the current pointer, or ``None`` if missing / unparseable."""
    return _read(active_pointer_path())


def _read(p: Path) -> ActivePointer | None:
    if not p.is_file():
        return None
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    version = raw.get("version")
    if not isinstance(version, str) or not version:
        return None
    return ActivePointer(
        version=version,
        build_id=str(raw.get("build_id") or ""),
        installed_at=str(raw.get("installed_at") or ""),
    )


def _iso_now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def write_active_pointer(version: str, build_id: str = "") -> None:
    """Atomically write the active pointer; the release is no longer one that was left."""
    _write(active_pointer_path(), version, build_id)
    if version == left_version():
        left_pointer_path().unlink(missing_ok=True)
    list_version(version)


def left_version() -> str | None:
    """The version the user went back from: nothing brings exactly that one unasked."""
    left = _read(left_pointer_path())
    return left.version if left is not None else None


def note_left(pointer: ActivePointer) -> None:
    """Remember that the user went back from ``pointer``."""
    _write(left_pointer_path(), pointer.version, pointer.build_id)


def _write(p: Path, version: str, build_id: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": version,
        "build_id": build_id,
        "installed_at": _iso_now(),
    }
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)


def clear_active_pointer() -> None:
    """Remove the pointer file if present (used by ``reset``)."""
    p = active_pointer_path()
    if p.is_file():
        p.unlink()


__all__ = [
    "ActivePointer",
    "clear_active_pointer",
    "left_version",
    "note_left",
    "read_active_pointer",
    "write_active_pointer",
]
