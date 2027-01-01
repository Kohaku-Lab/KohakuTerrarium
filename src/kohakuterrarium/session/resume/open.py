"""Open and inspect session files for resume.

Shared by the sync and async resume flows: migration-aware store opening,
workspace preflight, and session-type detection. Pure file work — callers
decide which thread or executor runs it.
"""

from pathlib import Path

from kohakuterrarium.errors import SessionLockedError, SessionNotResumableError
from kohakuterrarium.session.migrations import (
    ensure_latest_version,
    latest_readable_version,
)
from kohakuterrarium.session.output.text_buffer import record_cut_off_texts
from kohakuterrarium.session.own.resuming import is_unread
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.repair.mend import mend_if_broken, own_drives
from kohakuterrarium.session.repair.older import keep_older_writes
from kohakuterrarium.session.readonly.target import reject_retired_writer
from kohakuterrarium.session.store.lifecycle.version import SessionFormatError
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import report_progress
from kohakuterrarium.utils.config_dir import is_folder

logger = get_logger(__name__)


def open_store_with_migration(
    session_path: str | Path, *, writer_lock: bool = False
) -> SessionStore:
    """Open a session file, auto-migrating older formats upward first.

    Migration resolves the newest readable file while preserving the original
    path in failures. Live resumes may request a writer lock, and what they write to
    is looked through for damage first and gets the text its last process had begun;
    preview consumers remain lock-free.
    """
    report_progress("opening")
    try:
        resolved = ensure_latest_version(session_path, thorough=writer_lock)
    except SessionLockedError:
        raise
    except Exception as exc:
        raise RuntimeError(
            f"Failed to migrate session at {session_path}: {exc}"
        ) from exc
    report_progress("loading")
    if str(resolved) != str(session_path):
        logger.info(
            "Session auto-migrated before resume",
            original=str(session_path),
            opened=str(resolved),
        )
    if writer_lock:
        _keep_older_writes(resolved)
        # A conversion leaves Drives that lay beside the new name already.
        if live_store_for(resolved) is None:
            own_drives(resolved)
    store = _open_mended(resolved, writer_lock)
    if writer_lock:
        try:
            if not latest_readable_version(session_path).samefile(resolved):
                # Another process converted it before this one had the lock.
                store.close(update_status=False)
                return open_store_with_migration(session_path, writer_lock=True)
            reject_retired_writer(store)
            record_cut_off_texts(store)
            store.take_left_events()
        except BaseException:
            store.close(update_status=False)
            raise
    return store


def _open_mended(path: Path, writer_lock: bool) -> SessionStore:
    """Open ``path``; when damage deep in the file is in the way, mend it first."""
    try:
        return SessionStore(path, writer_lock=writer_lock)
    except (SessionLockedError, SessionFormatError):
        raise
    except Exception:
        if not mend_if_broken(path, thorough=True):
            raise
        return SessionStore(path, writer_lock=writer_lock)


def _keep_older_writes(path: Path) -> None:
    try:
        keep_older_writes(path)
    except Exception as exc:
        logger.warning(
            "Old file of a session not looked at", path=str(path), error=str(exc)
        )


def preflight_legacy_workspace(
    session_path: str | Path,
    pwd_override: str | None = None,
) -> str:
    """Resolve a legacy workspace without migration or writer acquisition."""
    path = latest_readable_version(session_path)
    meta = read_session_meta(path)
    dirty_state = meta.get("workspace_resume_state")
    if isinstance(dirty_state, dict) and dirty_state.get("status") == "partial_dirty":
        raise SessionNotResumableError(
            "Session has an incomplete workspace rollback and must be repaired"
        )
    saved_pwd = meta.get("pwd")
    pwd = pwd_override or saved_pwd
    if not pwd_override and is_unread(path, meta):
        return str(pwd)
    if not (pwd and is_folder(pwd)):
        source = "override" if pwd_override else "saved"
        raise SessionNotResumableError(
            f"The {source} working directory is missing or invalid: {pwd!r}. "
            "Choose a replacement directory or open the session history."
        )
    return str(Path(pwd).resolve())


def detect_session_type(session_path: str | Path) -> str:
    """Detect whether a session file is an agent or terrarium.

    Resolve migrations first so detection reflects the newest readable file.
    Missing type metadata defaults to ``"agent"``.
    """
    try:
        resolved = ensure_latest_version(session_path)
    except Exception:
        resolved = Path(session_path)
    store = SessionStore(resolved)
    try:
        meta = store.load_meta()
        return meta.get("config_type", "agent")
    finally:
        store.close(update_status=False)
