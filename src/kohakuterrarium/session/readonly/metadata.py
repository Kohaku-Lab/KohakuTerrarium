"""Strictly read session metadata without writing to the session file family."""

import errno
import os
from pathlib import Path
from typing import Any

from kohakuvault.errors import KohakuVaultError

from kohakuterrarium.session.moved import followed_meta, keys_to_follow, only
from kohakuterrarium.session.occupancy.gate import ResourceReleaseError, acquire_legacy
from kohakuterrarium.session.store.records.secret_rows import shown_row
from kohakuterrarium.session.vault.handles import dispose
from kohakuterrarium.session.vault.io import key_text, read_prefix
from kohakuterrarium.session.vault.lenient import is_damage, is_damaged_value
from kohakuterrarium.session.vault.library import KVault
from kohakuterrarium.session.vault.read import (
    open_read_table,
    undid_cut_off,
    uri_for_full_disk,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.logging import get_logger

copy_legacy_index_only = deferred(
    "kohakuterrarium.session.search.legacy:copy_legacy_index_only"
)

logger = get_logger(__name__)


class MetaDecodeError(ValueError):
    """A strict metadata read met a value it cannot decode."""


def validate_metadata_keys(keys: tuple[str, ...] | None) -> None:
    """Validate an optional selection of metadata keys."""
    if keys is not None and (
        not isinstance(keys, tuple) or any(not isinstance(key, str) for key in keys)
    ):
        raise TypeError("metadata keys must be a tuple of strings or None")


def _without_damage(key: Any, error: Exception) -> None:
    """Leave out a damaged row; any other failure ends the read."""
    if not (is_damage(error) or isinstance(error, ValueError)):
        raise error
    logger.warning("Damaged metadata left out", key=key_text(key), error=str(error))


class MetaTableRead:
    """One read of a session's ``meta`` table that records handle release.

    ``released`` is False only while a native handle may still be open, which
    is what an occupancy lease must report when it finishes. A damaged row is
    left out; ``strict_values`` raises :class:`MetaDecodeError` for a damaged one
    among ``keys``. A missing table reads as ``{}`` when ``missing_ok`` or when strict
    admission recognizes a search index file.
    """

    def __init__(
        self,
        source: Path,
        *,
        missing_ok: bool,
        strict_open: bool = False,
        strict_values: bool = False,
        keys: tuple[str, ...] | None = None,
    ) -> None:
        validate_metadata_keys(keys)
        self.keys = keys
        self.source = source
        self.missing_ok = missing_ok
        self.strict_open = strict_open
        self.strict_values = strict_values
        self.released = True
        self.close_error: BaseException | None = None

    def run(self) -> dict[str, Any]:
        """Return decoded rows; open and read failures propagate.

        A close failure is kept in ``close_error`` instead of being raised.
        """
        if self.strict_open:
            self.released = False
            try:
                vault = self._open_strictly()
            except (FileNotFoundError, PermissionError):
                self.released = True
                raise
            except Exception as exc:
                if (
                    type(exc) is KohakuVaultError
                    and str(exc) == "SQLite error: no such table: meta"
                ):
                    self.released = True
                    if copy_legacy_index_only(self.source):
                        return {}
                    raise
                raise ResourceReleaseError(
                    f"Session metadata open failed: {exc}"
                ) from exc
        else:
            vault = open_read_table(self.source, "meta", snapshot=True)
        if vault is None:
            if self.missing_ok:
                return {}
            raise FileNotFoundError(f"Session has no meta table: {self.source}")
        self.released = False
        try:
            if self.strict_open:
                vault.enable_auto_pack()
            if self.keys is not None:
                selected = {}
                for key in dict.fromkeys(self.keys):
                    found = self._selected(vault, key)
                    if found is not None:
                        selected[key] = shown_row(key, found[0])
                return selected
            rows = read_prefix(
                vault, what="session metadata", on_unreadable=_without_damage
            )
            return {key_text(key): shown_row(key, value) for key, value in rows}
        finally:
            try:
                self.released = dispose(vault)
            except BaseException as exc:
                self.close_error = exc
                self.released = False

    def _open_strictly(self) -> KVault:
        options = {
            "table": "meta",
            "read_only": True,
            "enable_wal": False,
            "mmap_size": 0,
            "cache_kb": 1024,
            "reader_cache_kb": 1024,
            "reader_idle_limit": 1,
        }
        try:
            return KVault(self.source, **options)
        except KohakuVaultError as exc:
            if undid_cut_off(exc, self.source):
                return KVault(self.source, **options)
            if still := uri_for_full_disk(exc, self.source):
                return KVault(still, **options)
            raise

    def _selected(self, vault: KVault, key: str) -> tuple[Any] | None:
        """The value of ``key`` in a tuple; None when it is absent or damaged."""
        try:
            value = vault[key]
            if not is_damaged_value(value):
                return (value,)
            problem: Exception = ValueError("cut short")
        except KeyError:
            return None
        except Exception as exc:
            if not is_damage(exc):
                raise
            problem = exc
        if self.strict_values:
            raise MetaDecodeError(f"Damaged metadata: {key}") from problem
        _without_damage(key, problem)
        return None


def read_strict_session_meta(
    path: str | Path, *, keys: tuple[str, ...] | None = None
) -> dict[str, Any]:
    """Read metadata for writable admission with strict resource cleanup.

    Raises ``FileNotFoundError`` when the file was deleted meanwhile, whatever the
    read said then.
    """
    validate_metadata_keys(keys)
    source = coerce_fs_path(path).expanduser().resolve(strict=True)
    lease = acquire_legacy(source, "read_format")
    read = MetaTableRead(
        source, missing_ok=False, strict_open=True, strict_values=True, keys=keys
    )
    was = _which(source)
    try:
        return _run_strictly(read)
    except Exception as exc:
        if (now := _which(source)) is not None and now == was:
            raise
        # Nothing of what is at the path now can be held by this read.
        read.released = True
        raise FileNotFoundError(
            errno.ENOENT, "Deleted while it was read", str(source)
        ) from exc
    finally:
        lease.finish(source_released=read.released)


def _which(path: Path) -> tuple[int, ...] | None:
    """Tells the file at ``path`` from another one put there later; None for none."""
    try:
        found = os.stat(path)
    except OSError:
        return None
    made = getattr(found, "st_birthtime_ns", 0) or getattr(found, "st_birthtime", 0)
    return found.st_dev, found.st_ino, made


def _run_strictly(read: MetaTableRead) -> dict[str, Any]:
    """The rows of ``read``; raises also when its handle may still be open."""
    primary = None
    try:
        meta = read.run()
    except BaseException as exc:
        primary = exc
    if primary is not None and not isinstance(primary, Exception):
        primary.metadata_cleanup_errors = (
            () if read.close_error is None else (read.close_error,)
        )
        raise primary
    if read.close_error is not None and not isinstance(read.close_error, Exception):
        raise read.close_error from primary
    if isinstance(primary, ResourceReleaseError) and read.close_error is None:
        raise primary
    if read.close_error is not None or not read.released:
        error = ResourceReleaseError("Session metadata release failed")
        error.cleanup_errors = () if read.close_error is None else (read.close_error,)
        raise error from (primary if primary is not None else read.close_error)
    if primary is not None:
        raise primary
    return meta


def read_session_meta(
    path: str | Path,
    *,
    keys: tuple[str, ...] | None = None,
    strict_values: bool = False,
) -> dict[str, Any]:
    """Return metadata without creating WAL, SHM, schema, or status writes.

    A damaged row is left out, or raises with ``strict_values`` when selected.
    A failed handle close is logged and leaves the file's occupancy uncertain.
    Paths in it are where they are now, also after KT was moved.
    """
    validate_metadata_keys(keys)
    source = coerce_fs_path(path).expanduser().resolve(strict=True)
    lease = acquire_legacy(source, "read_meta")
    read = MetaTableRead(
        source,
        missing_ok=True,
        strict_values=strict_values,
        keys=keys_to_follow(keys),
    )
    try:
        meta = read.run()
        if read.close_error is not None:
            logger.warning(
                "Failed to close read-only session metadata",
                error=str(read.close_error),
            )
        return only(followed_meta(meta), keys)
    finally:
        lease.finish(source_released=read.released)
