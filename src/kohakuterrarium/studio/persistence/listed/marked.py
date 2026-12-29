"""Saved sessions in the order of the user's marks: the pinned ones, the others, those put away."""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.studio.persistence.projects.marks import SessionMarks, marks_now
from kohakuterrarium.studio.persistence.session_index.current import CurrentEntries


@dataclass(frozen=True)
class Marked:
    """The files of a list: those ``seen``, pinned ones first, and those put ``away``."""

    marks: SessionMarks
    seen: list[Path]
    away: list[Path]


def by_marks(files: Iterable[Path], known: CurrentEntries) -> Marked:
    """Sort ``files``, which keep their order otherwise (blocking).

    The sessions of Studio and the pearls that somebody gave are in neither list.
    One put away that has a question to the user is seen while it does.
    """
    marks = marks_now(known)

    def is_away(path: Path) -> bool:
        if normalize_session_stem(path) not in marks.hidden:
            return False
        saved = known.of(path)
        return saved is None or not saved.questions

    seen, away = [], []
    for path in known.of_user(files):
        (away if is_away(path) else seen).append(path)
    seen.sort(key=lambda path: normalize_session_stem(path) not in marks.pinned)
    return Marked(marks, seen, away)


__all__ = ["Marked", "by_marks"]
