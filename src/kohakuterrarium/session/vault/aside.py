"""Rows that a session file did not take before it was closed, kept in a file elsewhere.

Such a file is in KT's folder, or in the user's folder for temporary files when that
cannot be written either. The next store that opens the session to write takes it in.
"""

import getpass
import hashlib
import os
import tempfile
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
from typing import Any

from kohakuterrarium.session.vault.handles import dispose
from kohakuterrarium.session.vault.held import HeldWrites, Waiting
from kohakuterrarium.session.vault.lenient import is_in_use
from kohakuterrarium.session.vault.library import open_table
from kohakuterrarium.session.vault.read import open_read_file
from kohakuterrarium.session.vault.states import NotEarlierError, missing_of_whole
from kohakuterrarium.utils.config_dir import config_dir, config_path
from kohakuterrarium.utils.file.atomic import replace_file
from kohakuterrarium.utils.file.look import file_key
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_FOLDER = "unsaved"
_ENDING = ".kvault"
# The ending of a file with every row of a session, whose own file is not at its path.
_WHOLE = ".whole" + _ENDING
# Rows that are copied by one commit.
_CHUNK = 500
# The table with the session's path and the deleted keys of each table.
_ABOUT = "about"
# Sessions this process closed whose rows no place took.
_lost: list[str] = []


@dataclass(frozen=True, slots=True)
class KeptAside:
    """What is kept for the session file ``session``, in ``file``.

    That is the ``whole`` session, or what is to be added to it.
    """

    session: Path
    file: Path
    whole: bool


def _temporary() -> Path:
    try:
        user = getpass.getuser()
    except (KeyError, OSError, ImportError):
        user = "user"
    digest = hashlib.sha256(user.encode()).hexdigest()[:8]
    return Path(tempfile.gettempdir()) / f"kohakuterrarium-{_FOLDER}-{digest}"


def _name(session: str | Path, ending: str = _ENDING) -> str:
    path = os.path.normcase(os.path.abspath(session))
    digest = hashlib.sha256(path.encode("utf-8", "surrogatepass")).hexdigest()
    return f"{digest[:32]}{ending}"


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
    """What is kept for ``session``, whatever name of its folder it was closed under.

    The whole session comes before what was to be added to it.
    """
    found = [file for file in _files() if _is_for(file, session)]
    return sorted(found, key=lambda file: not file.name.endswith(_WHOLE))


def _is_for(file: Path, session: str | Path) -> bool:
    if file.name in (_name(session), _name(session, _WHOLE)):
        return True
    try:
        named = _rows(file, _ABOUT)[b"session"]
    except Exception as error:  # noqa: BLE001 - it may be for another session
        logger.warning("Kept rows unreadable", path=str(file), error=str(error))
        return False
    return file_key(named) == file_key(session)


def _first_place(
    session: str | Path, ending: str, write: Callable[[Path], None]
) -> Path | None:
    """Have ``write`` make a file for ``session`` in the first folder that takes it."""
    for folder_of in (lambda: config_dir() / _FOLDER, _temporary):
        try:
            folder = folder_of()
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            if _is_own(folder):
                write(file := folder / _name(session, ending))
                return file
        except _UnreadableError:
            raise
        except Exception as error:  # noqa: BLE001 - the next place may work
            logger.warning("Rows not kept aside", path=str(session), error=str(error))
    return None


def keep_aside(session: str | Path, waiting: Mapping[str, Waiting]) -> Path | None:
    """Write what waits for ``session`` to a place that works; None when none does."""
    file = _first_place(session, _ENDING, lambda file: _write(file, session, waiting))
    if file is None:
        _lost.append(str(session))
        logger.error("The latest messages of a session are lost", path=str(session))
        return None
    logger.warning(
        "Session closed before its file took everything; the rest waits elsewhere",
        path=str(session),
        kept=str(file),
    )
    return file


class _UnreadableError(Exception):
    """The file whose rows are to be kept cannot be read any more."""


class _BusyError(_UnreadableError):
    """The same, but only for now."""


def _read_all(table: Any, left_out: Iterable[bytes]) -> Iterator[tuple[bytes, Any]]:
    skipped = frozenset(left_out)
    try:
        for key, value in table.items():
            if key not in skipped:
                yield key, value
    except Exception as error:
        problem = _BusyError if is_in_use(error) else _UnreadableError
        raise problem(str(error)) from error


def keep_whole(
    session: str | Path,
    tables: Mapping[str, Any],
    left_out: Mapping[str, list[bytes]],
) -> bool:
    """Copy the ``tables`` of ``session`` to a place that works, without ``left_out``.

    False when the tables cannot be read; no place that takes them is an error.
    """
    about = {
        "session": str(session),
        "gone": {name: [] for name in tables},
        "left_out": {name: list(keys) for name, keys in left_out.items()},
    }

    def write(file: Path) -> None:
        with _made_whole(file) as partial:
            _put(partial, _ABOUT, about.items())
            for name, table in tables.items():
                _put(partial, name, _read_all(table, left_out.get(name, ())))

    try:
        file = _first_place(session, _WHOLE, write)
    except _BusyError:
        raise
    except _UnreadableError as error:
        logger.warning("Session cannot be read", path=str(session), error=str(error))
        return False
    if file is None:
        raise OSError(f"No place takes the rows of {session}")
    logger.warning(
        "Session kept elsewhere, as its file is not at its path any more",
        path=str(session),
        kept=str(file),
    )
    return True


def missing_of_kept(
    session: str | Path, there: Mapping[str, Any]
) -> dict[str, Waiting]:
    """What the tables ``there`` lack of the whole session that was kept aside.

    Raises ``NotEarlierError`` when they are not an earlier state of it.
    """
    for file in _files_of(session):
        if file.name.endswith(_WHOLE):
            return _missing(file, there)
    raise FileNotFoundError(f"What was kept of {session} is not there")


def _missing(file: Path, there: Mapping[str, Any]) -> dict[str, Waiting]:
    with open_read_file(file, snapshot=True) as kept:
        tables = {name: kept.kv(name) for name in (_ABOUT, *there)}
        for table in tables.values():
            table.enable_auto_pack()
        left_out = tables.pop(_ABOUT)[b"left_out"]
        return missing_of_whole(there, tables, left_out)


def forget_whole(session: str | Path) -> None:
    """Drop the whole session that was kept aside; its file has everything."""
    for file in _files_of(session):
        if file.name.endswith(_WHOLE):
            file.unlink(missing_ok=True)


def _write(file: Path, session: str | Path, waiting: Mapping[str, Waiting]) -> None:
    if file.exists():
        # Another handle of the session was closed before.
        waiting = _joined(_read(file), waiting)
    with _made_whole(file) as partial:
        gone = {name: left.gone for name, left in waiting.items()}
        about = {"session": str(session), "gone": gone}
        _put(partial, _ABOUT, about.items())
        for name, left in waiting.items():
            _put(partial, name, left.rows.items())


@contextmanager
def _made_whole(file: Path) -> Iterator[Path]:
    """A file to write to that becomes ``file`` at the end of the block, or is dropped."""
    partial = file.with_suffix(".part")
    partial.unlink(missing_ok=True)
    try:
        yield partial
        replace_file(partial, file)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise


def _put(file: Path, table: str, rows: Iterable[tuple[Any, Any]]) -> None:
    into = open_table(file, table)
    try:
        into.enable_auto_pack()
        rows = iter(rows)
        while chunk := list(islice(rows, _CHUNK)):
            into.put_many(chunk)
    finally:
        dispose(into)


def _rows(file: Path, table: str) -> dict[bytes, Any]:
    out = open_table(file, table)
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
    went_on = False
    for file in _files_of(session):
        try:
            if file.name.endswith(_WHOLE):
                try:
                    waiting = _missing(file, writes.opened_tables())
                except NotEarlierError:
                    went_on = True
            else:
                waiting = _read(file)
            # What was to be added to a session that is another one goes with it.
            went_on = went_on or not writes.goes_with(waiting)
            if went_on:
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
    found = {}
    for file in _files():
        try:
            if file.stat().st_mtime >= since:
                session = _rows(file, _ABOUT)[b"session"]
                kept = KeptAside(Path(session), file, file.name.endswith(_WHOLE))
                if kept.whole or session not in found:
                    found[session] = kept
        except Exception as error:  # noqa: BLE001 - others are still told of
            logger.warning("Kept rows unreadable", path=str(file), error=str(error))
    return list(found.values())


__all__ = [
    "KeptAside",
    "forget",
    "forget_whole",
    "keep_aside",
    "keep_whole",
    "kept_aside",
    "lost_here",
    "missing_of_kept",
    "take_in",
    "waits_for",
]
