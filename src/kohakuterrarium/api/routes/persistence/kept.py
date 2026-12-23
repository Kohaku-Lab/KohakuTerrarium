"""Which saved sessions somebody in this process keeps for itself, as a Gem does."""

from pathlib import Path

from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.resume.target import current_file
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.live.tracking import kept_by, kept_files


def kept_names(session_dir: str | Path) -> dict[str, dict[str, str]]:
    """The saved name of each kept session in the folder, and who keeps it."""
    names = {}
    here = Path(session_dir).resolve(strict=False)
    for path, by in kept_files():
        if path.resolve(strict=False).parent != here:
            continue
        keeper: dict[str, str] | None = by
        try:
            with SessionReadView(current_file(path)) as reader:
                keeper = kept_by(path, reader.get("meta", "started_by"))
        except Exception:  # noqa: BLE001 - it is just being loaded, by its keeper
            pass
        if keeper is not None:
            names[normalize_session_stem(path)] = keeper
    return names


__all__ = ["kept_names"]
