"""Rows that a session file did not take before it was closed, kept in a file elsewhere.

Such a file is in KT's folder, or in the user's folder for temporary files when that
cannot be written either. The next store that opens the session to write takes it in.
"""

import getpass
import hashlib
import os
import tempfile
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.session.vault.handles import dispose
from kohakuterrarium.session.vault.held import HeldWrites, Waiting
from kohakuterrarium.session.vault.library import KVault
from kohakuterrarium.utils.config_dir import config_dir, config_path
from kohakuterrarium.utils.file.atomic import replace_file
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_FOLDER = "unsaved"
_ENDING = ".kvault"
# The table with the session's path and the deleted keys of each table.
_ABOUT = "about"
# Sessions this process closed whose rows no place took.
_lost: list[str] = []


@dataclass(frozen=True, slots=True)
class KeptAside:
    """What is kept for the session file ``session``, in ``file``."""

    session: Path
    file: Path


def _temporary() -> Path:
    try:
        user = getpass.getuser()
    except (KeyError, OSError, ImportError):
        user = "user"
    digest = hashlib.sha256(user.encode()).hexdigest()[:8]
    return Path(tempfile.gettempdir()) / f"kohakuterrarium-{_FOLDER}-{digest}"


def _name(session: str | Path) -> str:
    path = os.path.normcase(os.path.abspath(session))
    digest = hashlib.sha256(path.encode("utf-8", "surrogatepass")).hexdigest()
    return f"{digest[:32]}{_ENDING}"


def _is_own(folder: Path) -> bool:
    """Whether nobody else can have put files into ``folder``."""
    try:
        owner = folder.lstat().st_uid
    except OSError:
        return False
    return not hasattr(os, "getuid") or owner == os.getuid()


def _files() -> Iterator[Path]:
    for folder in (config_path() / _FOLDER, _temporary()):
        if _is_own(folder):
            yield from sorted(folder.glob(f"*{_ENDING}"))


def _files_of(session: str | Path) -> list[Path]:
    name = _name(session)
    folders = (config_path() / _FOLDER, _temporary())
    return [folder / name for folder in folders if (folder / name).exists()]


def keep_aside(session: str | Path, waiting: Mapping[str, Waiting]) -> Path | None:
    """Write what waits for ``session`` to a place that works; None when none does."""
    for folder_of in (lambda: config_dir() / _FOLDER, _temporary):
        try:
            folder = folder_of()
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            if not _is_own(folder):
                continue
            file = folder / _name(session)
            _write(file, session, waiting)
        except Exception as error:  # noqa: BLE001 - the next place may work
            logger.warning("Rows not kept aside", path=str(session), error=str(error))
            continue
        logger.warning(
            "Session closed before its file took everything; the rest waits elsewhere",
            path=str(session),
            kept=str(file),
        )
        return file
    _lost.append(str(session))
    logger.error("The latest messages of a session are lost", path=str(session))
    return None


def _write(file: Path, session: str | Path, waiting: Mapping[str, Waiting]) -> None:
    if file.exists():
        # Another handle of the session was closed before.
        waiting = _joined(_read(file), waiting)
    partial = file.with_suffix(".part")
    partial.unlink(missing_ok=True)
    try:
        gone = {name: left.gone for name, left in waiting.items()}
        _put(partial, _ABOUT, {"session": str(session), "gone": gone})
        for name, left in waiting.items():
            _put(partial, name, left.rows)
        replace_file(partial, file)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise


def _put(file: Path, table: str, rows: Mapping[Any, Any]) -> None:
    into = KVault(str(file), table=table)
    try:
        into.enable_auto_pack()
        into.put_many(list(rows.items()))
    finally:
        dispose(into)


def _rows(file: Path, table: str) -> dict[bytes, Any]:
    out = KVault(str(file), table=table)
    try:
        out.enable_auto_pack()
        return dict(out.items())
    finally:
        dispose(out)


def _read(file: Path) -> dict[str, Waiting]:
    gone = _rows(file, _ABOUT)[b"gone"]
    return {name: Waiting(_rows(file, name), gone[name]) for name in gone}


def _joined(
    earlier: Mapping[str, Waiting], later: Mapping[str, Waiting]
) -> dict[str, Waiting]:
    joined = dict(earlier)
    for name, new in later.items():
        old = earlier.get(name, Waiting({}, []))
        rows = {key: row for key, row in old.rows.items() if key not in new.gone}
        gone = [key for key in old.gone if key not in new.rows]
        joined[name] = Waiting(rows | new.rows, [*{*gone, *new.gone}])
    return joined


def take_in(session: str | Path, writes: HeldWrites) -> None:
    """Write what was kept aside for ``session`` to its file, whose tables are ``writes``.

    It stays aside while the file does not take it, and for good, under another name,
    when the session went on without it.
    """
    for file in _files_of(session):
        try:
            waiting = _read(file)
            if not writes.goes_with(waiting):
                other = file.with_suffix(".other")
                os.replace(file, other)
                logger.warning(
                    "Session went on without what was kept aside",
                    path=str(session),
                    kept=str(other),
                )
                continue
            writes.put_back(waiting)
            file.unlink()
        except Exception as error:  # noqa: BLE001 - the session opens without it
            logger.warning(
                "What was kept aside is not in the session yet",
                path=str(session),
                kept=str(file),
                error=str(error),
            )
        else:
            logger.info("Session has what was kept aside", path=str(session))


def forget(session: str | Path) -> None:
    """Drop what is kept aside for a session that was deleted."""
    for file in _files_of(session):
        file.unlink(missing_ok=True)


def waits_for(session: str | Path) -> bool:
    """Whether something is kept aside for ``session``."""
    return bool(_files_of(session))


def lost_here() -> list[str]:
    """The sessions whose latest messages no place took when this process closed them."""
    return list(_lost)


def kept_aside(since: float = 0.0) -> list[KeptAside]:
    """What waits aside, of what was put there from ``since`` (``time.time()``) on."""
    found = []
    for file in _files():
        try:
            if file.stat().st_mtime >= since:
                session = _rows(file, _ABOUT)[b"session"]
                found.append(KeptAside(Path(session), file))
        except Exception as error:  # noqa: BLE001 - others are still told of
            logger.warning("Kept rows unreadable", path=str(file), error=str(error))
    return found


__all__ = [
    "KeptAside",
    "forget",
    "keep_aside",
    "kept_aside",
    "lost_here",
    "take_in",
    "waits_for",
]
