"""How tools print paths: each one can be used as it stands in the next call."""

from collections.abc import Sequence
from pathlib import Path

from kohakuterrarium.utils.wording.common_start import common_start

# Stands for the folder that the first line of a folded list names.
FOLD = ".../"
# Characters a list must save before its common folder is written only once.
_WORTH_FOLDING = 1000


def shown_path(path: str | Path, folder: str | Path | None) -> str:
    """``path`` relative to the working ``folder`` when it lies inside, else absolute.

    Separators are ``/`` on every system, which every tool and shell takes.
    """
    path = Path(path)
    if folder is not None:
        for base in (Path, _resolved):
            try:
                return path.relative_to(base(folder)).as_posix()
            except ValueError:
                continue
    return path.as_posix()


def _resolved(folder: str | Path) -> Path:
    return Path(folder).resolve()


def shown_folder(path: str | Path, folder: str | Path | None) -> str:
    """Where a search looked, with the working ``folder`` spelled out."""
    if folder is None:
        return Path(path).as_posix()
    base, place = Path(folder).as_posix(), shown_path(path, folder)
    if place == ".":
        return f"the working folder {base}"
    return (
        place if Path(place).is_absolute() else f"{place} in the working folder {base}"
    )


def fold_paths(paths: Sequence[str]) -> tuple[str, list[str]]:
    """A first line and the ``paths`` of a list, one for each of its lines.

    The first line is empty unless the folder all of them share is long enough to be
    written once. Every path then starts with :data:`FOLD`, so that none can be taken
    for a whole path.
    """
    folders = [path.rpartition("/")[0] for path in paths]
    common = common_start([f"{folder}/" for folder in folders])
    common = common[: common.rfind("/") + 1]
    first = f"{FOLD} = {common}"
    if (len(common) - len(FOLD)) * len(paths) - len(first) < _WORTH_FOLDING:
        return "", list(paths)
    return first, [FOLD + path[len(common) :] for path in paths]


def unfold(first: str) -> str | None:
    """The folder that the first line of a folded list names; None for other lines."""
    mark, _, common = first.partition(" = ")
    return common if mark == FOLD and common.endswith("/") else None


__all__ = ["FOLD", "fold_paths", "shown_folder", "shown_path", "unfold"]
