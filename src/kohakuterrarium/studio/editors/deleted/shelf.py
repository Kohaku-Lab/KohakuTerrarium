"""Creatures, teams and parts that were deleted in Studio and can still come back.

Each account has them beside its sessions, for as many days as a deleted conversation. All
of this requires blocking.
"""

import os
import time
from collections.abc import Collection, Sequence
from pathlib import Path
from typing import Any
from uuid import uuid4

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.put_aside.files import (
    ROOT,
    Entry,
    Family,
    bring_back,
    clear_going,
    drop,
    entries,
    label_of,
    put,
)
from kohakuterrarium.studio.editors.utils_paths import sanitize_name
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace, find_config_file
from kohakuterrarium.studio.editors.workspace.manifest import (
    KNOWN_KINDS,
    list_again,
    take_off_list,
)
from kohakuterrarium.studio.editors.yaml.creature import (
    load_creature_file,
    save_creature_merged,
)
from kohakuterrarium.studio.persistence.recently_deleted.days import days_kept
from kohakuterrarium.utils.deleted import studio_shelf
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

CREATURES, TEAMS = "creatures", "teams"
# The folder of a workspace for each kind that is a folder.
FOLDERS = {CREATURES: "creatures", TEAMS: "terrariums"}
_RECIPES = ("terrarium.yaml", "terrarium.yml")
_DAY = 24 * 3600.0


def place_of(ws: LocalWorkspace, kind: str, name: str) -> Path:
    """The folder of a creature or team, or the file of a part; ``FileNotFoundError``."""
    name = sanitize_name(name)
    if kind in FOLDERS:
        place = ws.root_path / FOLDERS[kind] / name
        found: Path | None = place if os.path.lexists(place) else None
    elif kind in KNOWN_KINDS:
        found = ws._find_module_file(kind, name)
    else:
        raise ValueError(f"unknown kind: {kind!r}")
    if found is None:
        raise FileNotFoundError(f"{kind}/{name}")
    return found


def put_aside(
    ws: LocalWorkspace,
    kind: str,
    name: str,
    session_dir: Path,
    record: dict[str, Any] | None = None,
) -> Entry:
    """Put it aside with all that is in its folder, or beside the file of a part.

    ``record`` is what Studio remembers of it. Raises ``OSError`` when a file of it is
    held; then it stays.
    """
    place, root = place_of(ws, kind, name), ws.root_path
    beside = [] if kind in FOLDERS else _beside(place)
    shelf = studio_shelf(session_dir)
    shelf.mkdir(parents=True, exist_ok=True)
    if kind in FOLDERS and place.lstat().st_dev != shelf.stat().st_dev:
        _require_free(place)
    now = time.time()
    title = _shown_name(place, kind) if kind in FOLDERS else name
    files, size = _measure([place, *beside])
    about = {
        "at": now,
        ROOT: str(root),
        "kind": kind,
        "title": title,
        "files": files,
        "bytes": size,
        "listed": take_off_list(root, FOLDERS.get(kind, ""), place),
        "record": record,
    }
    stem = place.name if kind in FOLDERS else place.stem
    family = Family.of(root, stem, place, beside=beside)
    try:
        entry = put(shelf, label_of(now, title), [family], about)
    except OSError:
        list_again(root, about["listed"])
        raise
    finally:
        ws.forget_lists()
    return entry


def take_back(entry: Entry) -> Path:
    """Bring it back to where it was; its folder or file, under another name when that
    one is taken by now."""
    [family] = entry.families
    place = bring_back(entry)[family.name]
    about, kind = entry.about, entry.about["kind"]
    new = place.name if kind in FOLDERS else place.stem
    renamed = (family.name, new) if new != family.name else None
    list_again(entry.root, about.get("listed") or [], renamed)
    if renamed:
        _call_it(place, kind, *renamed)
    if entry.root.is_dir():
        LocalWorkspace(entry.root).forget_lists()
    return place


def deleted_in(session_dir: Path) -> list[Entry]:
    """What can be brought back, the oldest first."""
    return entries(studio_shelf(session_dir), rooted=True)


def find(session_dir: Path, ids: Collection[str] | None) -> list[Entry]:
    """The deletions ``ids``, or all with None; ``NotFoundError`` when none of them is there."""
    found = [one for one in deleted_in(session_dir) if ids is None or one.id in ids]
    if ids and not found:
        raise NotFoundError("This is not among what was deleted")
    return found


def row_of(entry: Entry, days: int) -> dict[str, Any]:
    """The row of a list; ``place`` is where it was, and ``until`` the time of its end."""
    about, [family] = entry.about, entry.families
    return {
        "id": entry.id,
        "kind": about.get("kind") or "",
        "name": family.name,
        "title": about.get("title") or family.name,
        "place": str(entry.root / family.current),
        "root": str(entry.root),
        "deleted_at": about["at"],
        "until": about["at"] + days * _DAY,
        "files": about.get("files") or 0,
        "bytes": about.get("bytes") or 0,
    }


def end(entries_: Sequence[Entry]) -> list[str]:
    """Delete them for good; the titles of those that are held and stay."""
    held = []
    for entry in entries_:
        try:
            drop(entry)
        except OSError as error:
            logger.warning("A deletion stays", path=str(entry.folder), error=str(error))
            held.append(str(entry.about.get("title") or ""))
    return held


def end_old(session_dir: Path) -> None:
    """Delete for good what was deleted longer ago than the days that are set."""
    shelf = studio_shelf(session_dir)
    if not shelf.is_dir():
        return
    clear_going(shelf)
    before = time.time() - days_kept() * _DAY
    end([one for one in deleted_in(session_dir) if one.about["at"] <= before])


def _beside(file: Path) -> list[Path]:
    """What is kept for the file of a part: its text for the model, its options."""
    return [
        one
        for one in sorted(file.parent.glob("*"))
        if one.is_file() and one != file and one.name.startswith(f"{file.stem}.")
        if one.suffix not in (".py", ".pyc")
    ]


def _shown_name(place: Path, kind: str) -> str:
    """What the page calls a creature or a team."""
    file = _config_in(place, kind)
    try:
        said = _named_in(load_creature_file(file)).get("name") if file else ""
    except Exception as error:  # noqa: BLE001 - a broken one is deleted too
        logger.info("Deleted without its name", path=str(place), error=str(error))
        said = ""
    return str(said or place.name)


def _config_in(place: Path, kind: str) -> Path | None:
    if kind == CREATURES:
        return find_config_file(place)
    return next((one for f in _RECIPES if (one := place / f).is_file()), None)


def _named_in(data: Any) -> Any:
    inner = data.get("terrarium")
    return inner if isinstance(inner, dict) else data


def _call_it(place: Path, kind: str, old: str, new: str) -> None:
    """Have the file of a creature or team say its new name, if it said the old one."""
    if kind not in FOLDERS or (file := _config_in(place, kind)) is None:
        return
    try:
        data = load_creature_file(file)
        if _named_in(data).get("name") == old:
            inner = _named_in(data) is not data
            name = {"name": new}
            save_creature_merged(file, {"terrarium": name} if inner else name)
    except Exception as error:  # noqa: BLE001 - it is back all the same
        logger.warning("Still says its old name", path=str(file), error=str(error))


def _measure(places: Sequence[Path]) -> tuple[int, int]:
    """How many files there are, and their bytes."""
    every = [
        Path(folder) / name
        for place in places
        for folder, _folders, names in os.walk(place)
        for name in names
    ]
    every += [place for place in places if place.is_file()]
    return len(every), sum(one.lstat().st_size for one in every)


def _require_free(folder: Path) -> None:
    """``OSError`` while somebody holds a file in ``folder``, which Windows tells only when
    the folder is renamed: a move to another disk would leave the rest of it there."""
    moved = folder.with_name(f"{folder.name}.{uuid4().hex[:8]}")
    folder.rename(moved)
    moved.rename(folder)


__all__ = [
    "CREATURES",
    "FOLDERS",
    "TEAMS",
    "deleted_in",
    "end",
    "end_old",
    "find",
    "place_of",
    "put_aside",
    "row_of",
    "take_back",
]
