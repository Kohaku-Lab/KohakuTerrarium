"""Discover and non-destructively migrate versioned session files.

Bare files retain their detected version, while migrated versions use ``.vN``
suffixes so source files remain available.
"""

import os
import re
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
from pathlib import Path

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.attach.service import attached_outputs
from kohakuterrarium.session.migrations import v1_to_v2
from kohakuterrarium.session.migrations.v4.copying import is_being_built
from kohakuterrarium.session.migrations.v4.migrate import migrate_v2, migrate_v3
from kohakuterrarium.session.readonly.metadata import (
    MetaDecodeError,
    read_session_meta,
)
from kohakuterrarium.session.occupancy.gate import acquire_legacy
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.repair.check import is_sound, looks_broken
from kohakuterrarium.session.store.lifecycle.lock import (
    acquire_writer_lock,
    release_writer_lock,
    unique_lock_authorities,
)
from kohakuterrarium.session.store.lifecycle.version import (
    FORMAT_VERSION,
    archive_family,
    detect_format_version,
    format_of_tables,
    require_writable_format,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Mending converts older files, so that module needs this package first.
mend_if_broken = deferred("kohakuterrarium.session.repair.mend:mend_if_broken")

# Every supported version increment requires a registered migration path.
MAX_SUPPORTED_VERSION: int = FORMAT_VERSION
# How many seconds a conversion by another process is waited for, and its first file.
_CONVERSION_WAIT = 60.0
_CONVERSION_START = 0.5

# Migrators build a fresh destination and must never modify their source.
MIGRATORS: dict[tuple[int, int], Callable[[str, str], None]] = {
    (1, 2): v1_to_v2.migrate,
    (2, 4): migrate_v2,
    (3, 4): migrate_v3,
}

_VERSION_SUFFIX_RE = re.compile(r"\.v(\d+)$")


def _strip_version_suffix(path: Path) -> Path:
    """Return the bare ``.kohakutr`` path for a versioned file.

    Paths without a version suffix are returned unchanged.
    """
    match = _VERSION_SUFFIX_RE.search(path.name)
    if match is None:
        return path
    return path.with_name(path.name[: match.start()])


def path_for_version(base_path: str | Path, version: int) -> Path:
    """Return the on-disk path for a specific format version.

    Version 1 uses the bare path; later versions use ``.vN`` suffixes.
    """
    bare = _strip_version_suffix(Path(base_path))
    if version <= 1:
        return bare
    return bare.with_name(f"{bare.name}.v{version}")


def _read_discovery_version(path: Path) -> int:
    """Describe a bare archive using the read-only discovery policy."""
    try:
        marker = ("format_version",)
        found = read_session_meta(path, keys=marker, strict_values=True)
        return int(found.get("format_version", 1))
    except MetaDecodeError:
        return format_of_tables(path)
    except Exception as exc:
        logger.warning(
            "Failed to probe bare session version",
            path=str(path),
            error=str(exc),
            exc_info=True,
        )
        return 1


def discover_versions(base_path: str | Path) -> list[tuple[int, Path]]:
    """Return every version file sharing ``base_path``'s basename.

    Results are descending by version. Bare-file versions come from metadata;
    suffixed files trust their filename and lose a tie to the bare file.
    """
    result: dict[int, Path] = {}
    for suffix_version, candidate in archive_family(base_path):
        if suffix_version is None:
            result[_read_discovery_version(candidate)] = candidate
        else:
            result.setdefault(suffix_version, candidate)

    return sorted(result.items(), key=lambda pair: pair[0], reverse=True)


def _chain(src_version: int, dst_version: int) -> list[tuple[int, int]]:
    """Build a chain of registered migrators from ``src`` to ``dst``.

    Choose the smallest registered upward step at each version and raise when
    the target is unreachable.
    """
    chain: list[tuple[int, int]] = []
    current = src_version
    while current < dst_version:
        next_steps = sorted(
            (pair for pair in MIGRATORS if pair[0] == current),
            key=lambda pair: pair[1],
        )
        if not next_steps:
            raise ValueError(
                f"No migrator registered from format v{current} (target v{dst_version})"
            )
        step = next_steps[0]
        chain.append(step)
        current = step[1]
    return chain


def migrate(source_path: str | Path, target_version: int) -> Path:
    """Migrate ``source_path`` upward until its version ≥ ``target_version``.

    Each step writes a separate versioned file and reuses an existing destination.
    Failed steps remove only their partial output and preserve valid earlier files.
    Raise :class:`SessionLockedError` while anything is writing to the source.
    """
    src = Path(source_path)
    if not src.exists():
        raise FileNotFoundError(src)

    require_writable_format(src)
    current_version = detect_format_version(src)
    if current_version >= target_version:
        return src

    current = src
    for step in _chain(current_version, target_version):
        with _held_still(current):
            current = _run_step(src, current, step)
    return current


@contextmanager
def _held_still(source: Path) -> Iterator[None]:
    """Be the only writer of ``source``, so that no later row misses the copy."""
    live = live_store_for(source)
    if live is not None and attached_outputs(live):
        raise SessionLockedError(
            f"Session is running in this process: {source}", holder_pid=os.getpid()
        )
    with ExitStack() as locks:
        for path in unique_lock_authorities([source, source.resolve()], ".lock"):
            locks.callback(release_writer_lock, acquire_writer_lock(path))
        yield


def _run_step(src: Path, current: Path, step: tuple[int, int]) -> Path:
    """Migrate ``current``, made from ``src``, by one step and return the new file."""
    src_v, dst_v = step
    dst_path = path_for_version(src, dst_v)
    if dst_path.exists():
        logger.info(
            "Session migration target already present",
            source=str(current),
            destination=str(dst_path),
            src_version=src_v,
            dst_version=dst_v,
        )
        return dst_path
    logger.info(
        "Migrating session format",
        source=str(current),
        destination=str(dst_path),
        src_version=src_v,
        dst_version=dst_v,
    )
    try:
        MIGRATORS[step](str(current), str(dst_path))
    except Exception as exc:
        # Earlier migration products remain valid independent session files.
        if dst_path.exists():
            lease = acquire_legacy(dst_path, "migration_failed_output_delete")
            try:
                dst_path.unlink()
            except OSError as cleanup_exc:
                logger.warning(
                    "Failed to remove partial migration output",
                    path=str(dst_path),
                    error=str(cleanup_exc),
                )
            finally:
                lease.finish(source_released=True)
        raise RuntimeError(
            f"Session migration v{src_v}→v{dst_v} failed for {src}: {exc}"
        ) from exc
    return dst_path


def latest_readable_version(base_path: str | Path) -> Path:
    """Pick the newest readable version without migrating or writing files."""
    candidates = discover_versions(base_path)
    if not candidates:
        return Path(base_path)
    # A damaged file is shown only when it is all there is.
    candidates = [c for c in candidates if not looks_broken(c[1])] or candidates
    readable = [
        candidate for candidate in candidates if candidate[0] <= MAX_SUPPORTED_VERSION
    ]
    return readable[0][1] if readable else candidates[0][1]


def ensure_latest_version(base_path: str | Path) -> Path:
    """Pick the newest readable version for ``base_path``, migrating if needed.

    Select the newest readable candidate and migrate it to the framework's
    maximum supported version when necessary. A damaged file is mended first.
    A session that is open for writing keeps its format until the next time it
    is opened; one that another process is converting is waited for.
    """
    candidates = discover_versions(base_path)
    if not candidates or candidates[0][0] > MAX_SUPPORTED_VERSION:
        require_writable_format(base_path)
    elif mend_if_broken(candidates[0][1]):
        candidates = discover_versions(base_path)
    if candidates:
        require_writable_format(candidates[0][1])
    else:
        # Preserve normal file-not-found behavior at the eventual open call.
        return Path(base_path)

    readable = [c for c in candidates if c[0] <= MAX_SUPPORTED_VERSION]
    if not readable:
        # Return the newest candidate so the downstream reader reports incompatibility.
        logger.warning(
            "All session files exceed supported format",
            base_path=str(base_path),
            max_supported=MAX_SUPPORTED_VERSION,
        )
        return candidates[0][1]

    best_version, best_path = readable[0]
    if best_version >= MAX_SUPPORTED_VERSION:
        return best_path

    logger.info(
        "Auto-migrating session to newest format",
        source=str(best_path),
        source_version=best_version,
        target_version=MAX_SUPPORTED_VERSION,
    )
    try:
        return _migrate_mended(best_path)
    except SessionLockedError as exc:
        converted = path_for_version(best_path, MAX_SUPPORTED_VERSION)
        if exc.holder_pid != os.getpid() and _made_by_another(converted):
            return ensure_latest_version(base_path)
        logger.info(
            "Session keeps its format while it is open",
            source=str(best_path),
            holder=exc.holder_pid,
        )
        return best_path


def _made_by_another(converted: Path) -> bool:
    """Wait while another process converts to ``converted``; whether it is there then."""
    start = time.monotonic()
    while not converted.exists():
        waited = time.monotonic() - start
        limit = _CONVERSION_WAIT if is_being_built(converted) else _CONVERSION_START
        if waited > limit:
            return False
        time.sleep(0.05)
    return True


def _migrate_mended(path: Path) -> Path:
    """Migrate ``path``; when damage deep in the file is in the way, mend it first."""
    try:
        return migrate(path, MAX_SUPPORTED_VERSION)
    except SessionLockedError:
        raise
    except Exception:
        if is_sound(path) or not mend_if_broken(path, thorough=True):
            raise
        return migrate(path, MAX_SUPPORTED_VERSION)


def migration_marker() -> str:
    """Return an ISO-8601 UTC timestamp used in migration metadata."""
    return datetime.now(timezone.utc).isoformat()
