"""The pointer that names the installed release to launch."""

import datetime as _dt
import json
from dataclasses import dataclass

from kohakuterrarium.launcher.paths import active_pointer_path


@dataclass
class ActivePointer:
    """Identify an installed release selected by an active pointer."""

    version: str
    build_id: str
    installed_at: str


def read_active_pointer() -> ActivePointer | None:
    """Return the current pointer, or ``None`` if missing / unparseable."""
    p = active_pointer_path()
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
    """Atomically write the active pointer."""
    p = active_pointer_path()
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
    "read_active_pointer",
    "write_active_pointer",
]
