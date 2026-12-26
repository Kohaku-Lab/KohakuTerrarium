"""Name the damage of a session file, in the same words everywhere (blocking)."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from kohakuterrarium.errors import SessionDamagedError
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.repair.check import is_damaged, is_database
from kohakuterrarium.session.repair.mark import FileMark, file_mark
from kohakuterrarium.session.repair.words import REPAIRABLE, SENTENCES, UNREADABLE
from kohakuterrarium.session.vault.apart.process import run_apart
from kohakuterrarium.session.vault.apart.program import is_corruption
from kohakuterrarium.session.vault.lenient import is_file_damage
from kohakuterrarium.utils.deferred import deferred

sound_older_file = deferred("kohakuterrarium.session.repair.mend:sound_older_file")

# What was found out about a file, as it was then.
_known: dict[str, tuple[FileMark | None, str]] = {}


def shows_damage(error: BaseException | None) -> bool:
    """Whether a read failed because the file is damaged, also behind other errors."""
    while error is not None:
        if isinstance(error, SessionDamagedError):
            return True
        if is_file_damage(error) or is_corruption(error):
            return True
        error = error.__cause__
    return False


def is_empty_file(path: Path) -> bool:
    """Whether nothing was ever kept in a file, and nobody here is about to fill it."""
    mark = file_mark(path)
    return mark is not None and not (mark[0] or mark[2]) and not live_store_for(path)


def damage_of(path: Path) -> str:
    """How a file that could not be read is damaged.

    ``REPAIRABLE`` when a resume makes a session of what is left of it or of an older
    file beside it, else ``UNREADABLE``. Found out once for a file as it is now.
    """
    key, mark = str(path), file_mark(path)
    known = _known.get(key)
    if known is None or known[0] != mark:
        kind = REPAIRABLE if _can_be_mended(path) else UNREADABLE
        known = _known[key] = (mark, kind)
    return known[1]


def known_damage(path: str | Path) -> str:
    """The damage already found in a file as it is now, or ""; reads nothing of it."""
    known = _known.get(str(path))
    return known[1] if known and known[0] == file_mark(Path(path)) else ""


def _can_be_mended(path: Path) -> bool:
    # Without its metadata nobody knows what the session was.
    if is_database(path) and run_apart("has_row", path, "meta"):
        return True
    return sound_older_file(path) is not None


def damaged_error(path: Path) -> SessionDamagedError:
    """What is raised for the damaged file at ``path``."""
    kind = damage_of(path)
    return SessionDamagedError(SENTENCES[kind].format(name=path.name), damage=kind)


@contextmanager
def damage_told(*paths: Path) -> Iterator[None]:
    """Raise :class:`SessionDamagedError` when a read of ``paths`` meets a damaged one."""
    try:
        yield
    except SessionDamagedError:
        raise
    except Exception as exc:
        empty = next((path for path in paths if is_empty_file(path)), None)
        if empty is None and not shows_damage(exc):
            raise
        raise damaged_error(empty or _damaged_one(paths)) from exc


def _damaged_one(paths: tuple[Path, ...]) -> Path:
    if len(paths) == 1:
        return paths[0]
    return next((path for path in paths if is_damaged(path)), paths[0])


__all__ = [
    "damage_of",
    "damage_told",
    "damaged_error",
    "is_empty_file",
    "known_damage",
    "shows_damage",
]
