"""The practice session that was left: how to come back to it, and when it stays closed."""

from pathlib import Path

from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.persistence.listed.rows import files_here, row_in
from kohakuterrarium.studio.persistence.store import default_session_dir
from kohakuterrarium.studio.setup import state
from kohakuterrarium.studio.setup.texts import text
from kohakuterrarium.studio.setup.tutorial import practice
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def way_back(lang: str) -> str:
    """One line with the command that resumes the last practice session, or empty."""
    folder = default_session_dir()
    if not state.load().practice_dir or not folder.is_dir():
        return ""
    guide = practice.creature_folder(practice.GUIDE)
    if not guide.is_dir():
        return ""
    for file in files_here(folder):
        if _config_of(file) == guide.resolve():
            row = row_in(folder, file)
            name = normalize_session_stem(row.path if row else file)
            return text("view.demo.back", lang, command=f"kt resume {name}")
    return ""


def stays_closed(file: Path) -> bool:
    """Whether ``file`` is a practice session that need not run any more (requires blocking).

    Its lessons are over, the user put no other creature into it, and there is a session
    that is no practice.
    """
    guide = practice.creature_folder(practice.GUIDE).resolve()
    if state.load().lesson or _config_of(file) != guide:
        return False
    agents = read_session_meta(file, keys=("agents",)).get("agents") or ()
    if not {practice.GUIDE, practice.REVIEWER}.issuperset(agents):
        return False
    return any(_config_of(other) != guide for other in files_here(file.parent))


def _config_of(file: Path) -> Path | None:
    try:
        config = read_session_meta(file, keys=("config_path",)).get("config_path")
    except Exception as error:  # noqa: BLE001 - who opens the file says what is wrong
        logger.warning("Session not read", path=str(file), error=str(error))
        return None
    return Path(config).resolve() if config else None
