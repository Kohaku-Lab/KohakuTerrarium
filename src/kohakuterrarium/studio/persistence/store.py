"""Per-session filesystem + history helpers for the persistence layer.

Filesystem and per-store operations live here so HTTP and programmatic
surfaces share one implementation. Listing, search, and aggregation belong to
the session-index sidecar; this module handles resolution, file enumeration,
deletion, history, and disk usage for individual sessions.
"""

import gc
import os
import shutil
import time
from collections.abc import Callable, Collection, Iterable, Iterator, Sequence
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any

from kohakuterrarium.core.conversation.slips import without_slips
from kohakuterrarium.session.repair.mend import damaged_files
from kohakuterrarium.session.occupancy.gate import acquire_legacy
from kohakuterrarium.session.files import session_file_of
from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.session.search.index_files import FOLDER as SEARCH_FOLDER
from kohakuterrarium.session.search.index_files import index_files
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.session.store.lifecycle.lock import (
    acquire_writer_lock,
    release_writer_lock,
    unique_lock_authorities as _unique_lock_authorities,
)
from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.session.vault.aside import forget as forget_kept
from kohakuterrarium.studio.persistence.artifacts.use import (
    remove_incoming,
    shown_elsewhere,
)
from kohakuterrarium.studio.persistence.delete_family import (
    detach_file_family,
    remove_detached_family,
)
from kohakuterrarium.studio.persistence.kept_keys import drop_unused, keys_of
from kohakuterrarium.studio.persistence.session_index import (
    open_session_index,
    sidecar_path_for,
)
from kohakuterrarium.studio.persistence.viewer.paths import (
    FoundFile,
    all_session_files,
    all_versions_for_session,
    resolve_session_path,
    session_file_groups,
)
from kohakuterrarium.studio.sessions import live as _live
from kohakuterrarium.terrarium.guest.record import DIRECT_PREFIX
from kohakuterrarium.session.drives import migration_lock as drive_migration_lock
from kohakuterrarium.utils.config_dir import saved_sessions_dir
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.file.share import on_this_computer
from kohakuterrarium.utils.logging import get_logger

screen_pictures = deferred_module("kohakuterrarium.screen.kept")

logger = get_logger(__name__)

# Explicit session directories avoid this process-wide default when callers
# require namespace isolation. Tests also replace the default directly.
_SESSION_DIR = Path.home() / ".kohakuterrarium" / "sessions"
_IMPORT_SESSION_DIR = _SESSION_DIR


def _session_dir() -> Path:
    """Return the session directory shared by persistence and lifecycle APIs.

    ``KT_SESSION_DIR`` has highest precedence. A replaced module default is
    honored next; otherwise the configured application directory is used.
    Values are read on every call so environment and test overrides remain
    live.
    """
    # Replacement is judged against the import-time value, not a HOME read now.
    replaced = _SESSION_DIR != _IMPORT_SESSION_DIR
    if replaced and not os.environ.get("KT_SESSION_DIR"):
        return _SESSION_DIR
    return saved_sessions_dir()


def all_session_files_default() -> list[Path]:
    """Return every supported session file under the default directory."""
    return all_session_files(_session_dir())


def disk_usage(session_dir: Path | None = None) -> dict[str, Any]:
    """What the saved sessions of one folder take on the disk, by file sizes alone.

    ``session_bytes`` are the files sessions are in now with their Drives and locks,
    ``old_bytes`` those of an older format that lie beside a newer one,
    ``search_bytes`` the list and the search indexes, and ``artifacts_bytes`` pictures
    and other files, also of deleted sessions. Copies of other machines count too.
    """
    session_dir = _session_dir() if session_dir is None else session_dir
    sizes = dict.fromkeys(("session", "old", "search", "artifacts"), 0)
    groups: list[list[FoundFile]] = []
    try:
        groups = session_file_groups(session_dir)
        older = {found.place for group in groups for found in group[1:]}
        folders = (session_dir, session_dir / MIRROR_FOLDER)
        for folder in dict.fromkeys((*folders, *map(on_this_computer, folders))):
            for kind, size in _sizes_in(folder, older):
                sizes[kind] += size
    except OSError as exc:
        logger.warning(
            "session directory scan failed; reporting what was found",
            path=str(session_dir),
            error=str(exc),
            exc_info=True,
        )
    ages = [group[0].stat.st_mtime for group in groups if group[0].stat]
    return {
        "count": len(groups),
        **{f"{kind}_bytes": size for kind, size in sizes.items()},
        "total_bytes": sum(sizes.values()),
        "oldest_at": min(ages, default=None),
        "newest_at": max(ages, default=None),
        "session_dir": str(session_dir),
    }


def _sizes_in(folder: Path, older: Collection[str]) -> Iterator[tuple[str, int]]:
    """``(kind, bytes)`` of everything of sessions that lies in ``folder``."""
    if not folder.is_dir():
        return
    with os.scandir(folder) as listed:
        entries = {entry.name: entry for entry in listed}
    lists, place = sidecar_path_for(folder).name, str(folder)
    for name, entry in entries.items():
        # Windows lists a database that is open with the size it had before.
        in_use = name.endswith("-wal") or f"{name}-wal" in entries
        file = Path(entry.path) if in_use else entry
        if name.endswith(".artifacts") or name == SEARCH_FOLDER:
            kind = "search" if name == SEARCH_FOLDER else "artifacts"
            yield kind, _size_below(entry.path)
        elif name.startswith(lists):
            yield "search", _size_of(file)
        elif session := session_file_of(name):
            older_one = os.path.join(place, session) in older
            yield "old" if older_one else "session", _size_of(file)


def _size_below(folder: str) -> int:
    return sum(
        _size_of(Path(root, name))
        for root, _dirs, names in os.walk(folder, followlinks=False)
        for name in names
    )


def _size_of(file: Path | os.DirEntry) -> int:
    try:
        return file.stat(follow_symlinks=False).st_size
    except OSError:
        return 0


def disk_usage_of(folders: Sequence[Path]) -> dict[str, Any]:
    """:func:`disk_usage` of several folders together, named after the first."""
    parts = [disk_usage(folder) for folder in folders]
    kinds = ("session", "old", "search", "artifacts", "total")
    summed = ("count", *(f"{kind}_bytes" for kind in kinds))
    oldest = [one["oldest_at"] for one in parts if one["oldest_at"] is not None]
    newest = [one["newest_at"] for one in parts if one["newest_at"] is not None]
    return {
        **{key: sum(one[key] for one in parts) for key in summed},
        "oldest_at": min(oldest, default=None),
        "newest_at": max(newest, default=None),
        "session_dir": parts[0]["session_dir"],
    }


def resolve_session_path_default(session_name: str) -> Path | None:
    """Resolve ``session_name`` against the default ``_SESSION_DIR``."""
    return resolve_session_path(session_name, _session_dir())


def resolve_session_path_in(session_name: str, session_dir: Path) -> Path | None:
    """Resolve ``session_name`` against an explicit ``session_dir``.

    The saved-session Drive viewer resolves inside the authenticated user's L4
    namespace (R1-01); it must never fall back to the process-global directory,
    so this takes the directory explicitly rather than reading the module global.
    """
    return resolve_session_path(session_name, session_dir)


def all_versions_for_session_default(session_name: str) -> list[Path]:
    """Every file belonging to the given session (v1 + v2 rollback pair)."""
    return all_versions_for_session(session_name, _session_dir())


def session_targets(store: SessionStore, meta: dict[str, Any]) -> list[str]:
    """Return ordered history targets: the creatures, then the channels.

    The creatures are those of the metadata; a session that lists none has those of
    its event and conversation keys.
    """
    names = list(meta.get("agents") or ()) or _recorded_agents(store)
    channels = [f"ch:{name}" for name in _channels_of(store, meta)]
    return [name for name in dict.fromkeys([*names, *channels]) if name]


def _recorded_agents(store: SessionStore) -> list[str]:
    events = [key for key, _event in store.get_all_events() if ":e" in key]
    keys = [
        key.decode() if isinstance(key, bytes) else key
        for key in store.conversation.keys()
    ]
    return [*(key.split(":e", 1)[0] for key in events), *keys]


def _channels_of(store: SessionStore, meta: dict[str, Any]) -> list[str]:
    """The channels a session has, and those it had that messages were written to.

    The direct channel of a creature is not one of them.
    """
    manifest = meta.get(MANIFEST_KEY) or {}
    if manifest:
        listed = manifest.get("channels") or ()
    else:
        listed = meta.get("terrarium_channels") or ()
    names = [one["name"] for one in listed if one.get("name") and not one.get("direct")]
    creatures = {one["name"] for one in listed if one.get("direct")}
    creatures.update(meta.get("agents") or ())
    moved = {one["old"]: one["upto"] for one in meta.get("channel_renames") or ()}
    for name, end in store.channel_ends().items():
        private = name in creatures or name.startswith(DIRECT_PREFIX)
        if end > moved.get(name, 0) and not private:
            names.append(name)
    return names


def session_history_payload(
    store: SessionStore,
    target: str,
    *,
    live_job_ids: set[str] | None = None,
) -> dict[str, Any]:
    """Return history for an agent, root, or channel target.

    ``live_job_ids`` identifies work still running in a live session so it is
    not synthesized as interrupted. Saved-session callers omit it because any
    unfinished persisted job is no longer active.
    """
    if target.startswith("ch:"):
        channel = target[3:]
        messages = store.get_channel_messages(channel)
        return {
            "target": target,
            "messages": [],
            "events": [
                {
                    "sender": "",
                    "content": "",
                    "ts": 0,
                    **m,
                    "type": "channel_message",
                    "channel": channel,
                }
                for m in messages
            ],
        }

    resumable = getattr(store, "get_resumable_events", None)
    if resumable is not None:
        events = resumable(target, live_job_ids=live_job_ids)
    else:
        events = store.get_events(target)
    return {
        "target": target,
        "messages": without_slips(store.load_conversation(target) or []),
        "events": events,
    }


def _unlink_with_retry(path: Path, attempts: int = 5, base_delay: float = 0.05) -> None:
    """Unlink a file, retrying transient Windows handle contention.

    Native store handles can outlive ``SessionStore.close`` briefly while
    refcount-driven cleanup finishes. Exponential backoff gives those handles
    time to close; persistent permission failures are re-raised after the
    bounded retry window. POSIX normally succeeds on the first attempt.
    """
    last_exc: OSError | None = None
    for i in range(attempts):
        try:
            path.unlink()
            return
        except FileNotFoundError:
            return
        except PermissionError as e:
            last_exc = e
            # Collection can release refcount-owned native SQLite handles
            # before the next attempt.
            gc.collect()
            time.sleep(base_delay * (2**i))
    assert last_exc is not None
    raise last_exc


def _sidecars_for(path: Path) -> list[Path]:
    """Return existing ``-wal`` / ``-shm`` sidecars for a SQLite file."""
    out: list[Path] = []
    for suffix in ("-wal", "-shm"):
        sidecar = path.with_name(path.name + suffix)
        if sidecar.exists():
            out.append(sidecar)
    return out


def _drive_sidecars_for(path: Path) -> list[Path]:
    """Return deletable Drive sidecars paired with a session database.

    The persistent ``.drives.migrate-lock`` is excluded because replacing its
    inode would allow processes to hold mutually ineffective locks.
    """
    return [
        candidate
        for suffix in (".drives", ".drives-wal", ".drives-shm")
        if (candidate := path.with_name(path.name + suffix)).exists()
    ]


def _path_identity(path: Path) -> str:
    """Return the occupancy/lock identity for a session file path."""
    return os.path.normcase(str(coerce_fs_path(path).expanduser().resolve()))


def _enroll_delete_targets(stack: ExitStack, targets: list[Path]) -> None:
    """Enroll unique resolved identities for a handle-free delete worker.

    Occupancy releases after family mutation, rollback, and lock unwind.
    """
    for key in sorted({_path_identity(path) for path in targets}):
        lease = acquire_legacy(key, "delete")
        stack.callback(lease.finish, source_released=True)


def default_session_dir() -> Path:
    """The folder sessions are saved in when no other is named."""
    return _session_dir()


def session_targets_of(
    session_name: str, session_dir: Path | None = None
) -> list[Path]:
    """Every file of the session called ``session_name``; none for a part of a name."""
    if session_dir is None:
        return all_versions_for_session_default(session_name)
    return all_versions_for_session(session_name, session_dir)


@contextmanager
def held_for_deletion(targets: list[Path]) -> Iterator[None]:
    """Hold these session files and their Drives; raises when somebody writes them."""
    writer_paths = _unique_lock_authorities(targets, ".lock")
    migration_paths = _unique_lock_authorities(targets, ".drives.migrate-lock")
    with ExitStack() as guards:
        _enroll_delete_targets(guards, targets)
        for key in writer_paths:
            lock = acquire_writer_lock(key)
            guards.callback(release_writer_lock, lock)
        for key in migration_paths:
            guards.enter_context(drive_migration_lock.drive_migration_guard(key))
        yield


def files_beside(path: Path) -> list[Path]:
    """The session file at ``path`` and what is there of its Drives and its database."""
    return [
        path,
        *_sidecars_for(path),
        *_drive_sidecars_for(path),
        *path.parent.glob(f"{path.name}.drives.split-intent.json*"),
    ]


def remove_files(targets: list[Path], more: Iterable[Path] = ()) -> list[Path]:
    """Delete held session files with what is beside them, and ``more``: all or none."""
    family = [file for path in targets for file in files_beside(path)]
    detached = detach_file_family([*family, *more])
    return remove_detached_family(detached, _unlink_with_retry)


def delete_session_files(
    session_name: str,
    session_dir: Path | None = None,
    *,
    artifacts: bool = False,
    shared: bool | None = None,
) -> list[Path]:
    """Delete a session file family; return the removed files.

    With ``artifacts`` its pictures, videos and other files go too, unless
    another saved session may show them, which ``shared`` says when it is known. The
    pictures kept of screens go in any case but that one, and what the key store has
    for the session unless another one needs it.
    An empty result means that no session has exactly this name. Index entries are
    purged immediately so list and stats views do not retain deleted sessions until
    reconciliation. Occupancy uses canonical source identities; writer/Drive locks
    protect listed targets without adding file-symlink referents. Mutation and index
    cleanup retain original targets.
    """
    targets = session_targets_of(session_name, session_dir)
    if not targets:
        return []

    keys = keys_of(*targets)
    with held_for_deletion(targets):
        screens = [artifacts_folder(path) / screen_pictures.FOLDER for path in targets]
        elsewhere = shared
        if shared is None:
            asks = artifacts or any(folder.is_dir() for folder in screens)
            elsewhere = asks and shown_elsewhere(targets)
        kept = not artifacts or elsewhere
        aside = [file for path in targets for file in damaged_files(path)]
        # One index serves every format of a session.
        aside += dict.fromkeys(file for path in targets for file in index_files(path))
        deleted = remove_files(targets, aside)
        for path, pictures in zip(targets, screens):
            if kept:
                if not elsewhere:
                    shutil.rmtree(pictures, ignore_errors=True)
                remove_incoming(artifacts_folder(path))
            else:
                _remove_artifacts(path)

    _purge_index_entries(targets, session_dir)
    for path in targets:
        _live.forget(path)
        forget_kept(path)
    drop_unused(keys, *targets)
    return deleted


def delete_when(path: Path, unneeded: Callable[[], bool]) -> bool:
    """Delete one session file if ``unneeded`` says so while nobody else can write it."""
    keys = keys_of(path)
    with held_for_deletion([path]):
        if not unneeded():
            return False
        remove_files([path], index_files(path))
    _purge_index_entries([path], path.parent)
    drop_unused(keys, path)
    return True


def _remove_artifacts(path: Path) -> None:
    """Remove the artifact folder of a deleted session file."""
    folder = artifacts_folder(path)
    for attempt in range(3):
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            return
        time.sleep(0.05 * 2**attempt)
    logger.warning("Artifacts of a deleted session are in use", folder=str(folder))


def _purge_index_entries(
    deleted_paths: list[Path], session_dir: Path | None = None
) -> None:
    """Best-effort removal of deleted filenames from the session index.

    Index failure cannot undo file deletion; reconciliation later removes any
    stale entries left behind.
    """
    try:
        session_dir = _session_dir() if session_dir is None else session_dir
        if not sidecar_path_for(session_dir).exists():
            return
        index = open_session_index(session_dir)
        for path in deleted_paths:
            index.delete(path.name)
    except Exception as exc:  # noqa: BLE001 — best-effort
        logger.warning(
            "session-index purge after delete failed", error=str(exc), exc_info=True
        )
