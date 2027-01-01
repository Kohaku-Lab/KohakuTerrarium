"""Which sessions belong to the creatures that are being raised (requires blocking)."""

import hashlib
import os
import re
import threading
from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import MISSING, Field, asdict, dataclass, field, fields
from pathlib import Path
from typing import Any
from uuid import uuid4

from kohakuterrarium.session.files import kept_path
from kohakuterrarium.studio.editors.utils_paths import free_name
from kohakuterrarium.utils.file.atomic import read_json, write_json
from kohakuterrarium.utils.file.look import file_key, stat_of

FILE = "raising.json"
# In the mark of a session: whose it is, whatever its folder is called later.
WHOSE = "creature"
# Where the recipes of a workspace are, beside its ``creatures``.
TEAMS = "terrariums"
# In place of the reason of a generation: the user made a team one creature again.
ONE_AGAIN = "one creature again"
# So many folders on other machines are known as those of one creature.
MOST_SENT = 50
# What a file says of one creature, without what is empty; and which state it is in.
Row = dict[str, Any]
Stamp = tuple[int, int, int] | None


def studio_folder(session_dir: str | Path) -> Path:
    """Where Studio keeps what belongs to the account of ``session_dir``."""
    return Path(session_dir).parent / "studio"


def is_team(folder: str | Path) -> bool:
    """Whether ``folder`` of a workspace is one of a team, not of a creature."""
    return Path(folder).parent.name == TEAMS


@dataclass
class Raised:
    """What Studio remembers of one creature or team; paths are of session files."""

    folder: str
    # What the marks of its sessions call it, for good; another one that gets its name
    # later has an id of its own.
    id: str = ""
    trial: str = ""
    keeper: str = ""
    # The state of its files that the trial was last loaded with.
    taken: str = ""
    # The same for each member of a team, by its name.
    taken_of: dict[str, str] = field(default_factory=dict)
    # The members of a team that have a new name, with the one the trial knows them by.
    renamed: dict[str, str] = field(default_factory=dict)
    # The turn of the trial up to which the keeper knows what was said, in a team for
    # each member.
    heard: int = 0
    heard_by: dict[str, int] = field(default_factory=dict)
    # The folder the trial works in.
    works_in: str = ""
    # The state of its files when the user asked the keeper for something, and what
    # they asked for; the state is ``before`` once a file changed.
    asked: str = ""
    asked_for: str = ""
    # The state of its files before the keeper last changed them.
    before: str = ""
    # What the user went back from, which the keeper has not heard yet.
    went_back: str = ""
    # The name its folder has now, once it was renamed.
    moved_to: str = ""
    # The first line of what the user wished for, until the creature has a name.
    wish: str = ""
    # Whether the keeper may make a team of it, as a page that shows teams says.
    grows: bool = False
    # The team or the creature that its conversations went on as.
    went_into: str = ""
    # Which picture stands for it, by ""; in a team for each member by its name.
    looks: dict[str, str] = field(default_factory=dict)
    # The folders its files went to other machines in, the newest last.
    sent_as: list[str] = field(default_factory=list)
    # Of a team: the folder of the creature it grew from, and the generation that one
    # was in then.
    grown_from: str = ""
    grown_at: str = ""

    @property
    def called(self) -> str:
        """What the user knows the creature by."""
        return self.wish or Path(self.folder).name


@dataclass(frozen=True)
class Saved:
    """What the file of records says, by creature, and in which state it was read."""

    stamp: Stamp = None
    rows: Mapping[str, Row] = field(default_factory=dict)
    trials: tuple[str, ...] = ()


@dataclass
class Records:
    """The record of every creature, in one file per folder of sessions.

    Another process may write the file too, as when accounts are turned on: what it
    changed comes in with :meth:`take_in`, and before every :meth:`save`.
    """

    home: Path
    _known: dict[str, Raised] = field(default_factory=dict)
    # Other folders with trials, of an account whose creatures these were before.
    _trials: list[str] = field(default_factory=list)
    # The file as it was read or written here last.
    _saved: Saved = field(default_factory=Saved)
    # Held while the file is written, and while it is read together with ``_saved``.
    _file: threading.RLock = field(default_factory=threading.RLock, repr=False)

    @classmethod
    def at(cls, session_dir: str | Path) -> "Records":
        """The records of the account whose sessions are in ``session_dir``."""
        records = cls(studio_folder(session_dir))
        records.take_in(records.changed())
        return records

    def changed(self) -> tuple[Saved, Saved] | None:
        """What was read before and what the file says now, if that can be read and changed."""
        with self._file:
            before, stamp = self._saved, _stamp(self.home / FILE)
            known = stamp in (None, before.stamp)
            saved = None if known else read_json(self.home / FILE)
        if not isinstance(saved, dict):
            return None
        kinds = {one.name: _kind_of(one) for one in fields(Raised)}
        # The paths of sessions as this KT names them, whoever wrote them.
        kinds |= {"trial": kept_path, "keeper": kept_path}
        rows = {
            folder_key(row["folder"]): {
                key: kinds[key](row[key]) for key in kinds.keys() & row.keys()
            }
            for row in saved.get("creatures") or []
            if isinstance(row, dict) and row.get("folder")
        }
        trials = tuple(str(one) for one in saved.get("trials") or [])
        return before, Saved(stamp, rows, trials)

    def take_in(self, changed: tuple[Saved, Saved] | None) -> None:
        """Have what :meth:`changed` found, but for creatures that changed here as well."""
        if changed is None or changed[0] is not self._saved:
            return
        before, now = changed
        for key in {**before.rows, **now.rows}:
            old, new = before.rows.get(key), now.rows.get(key)
            here = self._known.get(key)
            if new == old or _row(here) != old:
                continue
            if new is None:
                self._known.pop(key, None)
            elif here is None:
                self._known[key] = Raised(**deepcopy(new))
            else:  # Whoever has the record goes on with it.
                vars(here).update(vars(Raised(**deepcopy(new))))
        self._trials = [*dict.fromkeys([*self._trials, *now.trials])]
        self._saved = now

    def of(self, folder: str | Path) -> Raised:
        return self._known.setdefault(folder_key(folder), Raised(str(folder)))

    def known_as(self, folder: str | Path) -> Path:
        """``folder`` by the name under which there is a record of it: a session names the
        folder that links lead to (requires blocking)."""
        folder, known = Path(folder), dict(self._known)
        if folder_key(folder) in known:
            return folder
        name = os.path.normcase(folder.name)
        called = [Path(one.folder) for one in known.values() if not one.moved_to]
        near = [one for one in called if os.path.normcase(one.name) == name]
        real = file_key(folder) if near else ""
        return next((one for one in near if file_key(one) == real), folder)

    def look(self, folder: str | Path, name: str = "") -> str:
        """The picture kept for what is raised in ``folder``, in a team for its member
        ``name``; "" when there is none."""
        one = self._known.get(folder_key(folder))
        return one.looks.get(name, "") if one is not None else ""

    def keep_look(self, folder: str | Path, look: str, name: str = "") -> None:
        """Keep a picture for :meth:`look`."""
        if self.of(folder).moved_to:  # Another creature had the name before.
            self.forget(folder)
        self.of(folder).looks[name] = look

    def went_out(self, folder: str | Path, name: str) -> bool:
        """Note that what is raised in ``folder`` is in a folder ``name`` on another
        machine; whether that is new."""
        one = self._known.get(folder_key(folder))
        if one is None or name in one.sent_as:
            return False
        one.sent_as = [*one.sent_as, name][-MOST_SENT:]
        return True

    def sent_from(self, place: str) -> Path | None:
        """The folder here that ``place`` of another machine is a copy of."""
        parts = set(re.split(r"[\\/]", place))
        found = (one for one in self._known.values() if parts & {*one.sent_as})
        return next((Path(one.folder) for one in found), None)

    def rename(self, old: str | Path, new: str | Path) -> Raised:
        """The record goes along to ``new``; ``old`` says where it went."""
        moved = self._known.pop(folder_key(old), None) or Raised(str(old))
        moved.folder, moved.moved_to = str(new), ""
        self._known[folder_key(new)] = moved
        if folder_key(old) != folder_key(new):
            self._known[folder_key(old)] = Raised(str(old), moved_to=Path(new).name)
            for one in self._known.values():
                if one.went_into and folder_key(one.went_into) == folder_key(old):
                    one.went_into = str(new)
                if one.grown_from and folder_key(one.grown_from) == folder_key(old):
                    one.grown_from = str(new)
        return moved

    def sessions(self) -> dict[str, str]:
        """The folder of the creature for each session file that is kept."""
        return {
            path: one.folder
            for one in list(self._known.values())
            for path in (one.trial, one.keeper)
            if path
        }

    def become(self, old: str | Path, new: str | Path) -> Raised:
        """The conversations of ``old`` go on as those of ``new``, a team of it or one
        that is left of it. Of ``new`` its id and its pictures stay."""
        before = self.of(old)
        after = Raised(
            str(new),
            id=self.of(new).id,
            trial=before.trial,
            keeper=before.keeper,
            works_in=before.works_in,
            went_back=before.went_back,
            asked_for=before.asked_for,
            wish=before.wish,
            grows=True,
            looks=self.of(new).looks,
        )
        self._known[folder_key(new)] = after
        self._known[folder_key(old)] = Raised(
            str(old),
            id=before.id,
            wish=before.wish,
            went_into=str(new),
            looks=before.looks,
        )
        return after

    def id_of(self, folder: str | Path) -> str:
        """What the marks of its sessions call the creature."""
        one = self.of(folder)
        one.id = one.id or uuid4().hex[:12]
        return one.id

    def whose(self, folder: str | Path, creature: str = "") -> Raised | None:
        """The record of who has a session that names ``folder`` and the id ``creature``;
        None when that one is gone."""
        if not creature:
            return self.now(folder)
        return next((one for one in self._known.values() if one.id == creature), None)

    def now(self, folder: str | Path) -> Raised:
        """The record of the creature that ``folder`` was of, under the name it has now."""
        one = self._known.get(folder_key(folder)) or Raised(str(folder))
        while one.moved_to:
            moved = str(Path(one.folder).with_name(one.moved_to))
            one = self._known.get(folder_key(moved)) or Raised(moved)
        return one

    def is_of(self, mark: dict[str, str], folder: str | Path) -> bool:
        """Whether a session with that ``folder`` and ``creature`` in its row belongs to
        the creature that is in ``folder`` now."""
        one = self.whose(mark["folder"], mark.get(WHOSE, ""))
        return one is not None and folder_key(one.folder) == folder_key(folder)

    def under(self, folder: str | Path) -> list[Raised]:
        """The records of the creatures whose folders are in ``folder``."""
        home = folder_key(folder)
        return [
            one
            for one in self._known.values()
            if folder_key(Path(one.folder).parent) == home
        ]

    def forget(self, folder: str | Path) -> Row | None:
        """Know nothing of it any more; what was known, None when that was nothing."""
        return _row(self._known.pop(folder_key(folder), None))

    def remember(self, folder: str | Path, row: Row) -> None:
        """Know again what :meth:`forget` gave, of what is in ``folder`` now."""
        known = {one.name for one in fields(Raised)}
        row = {key: value for key, value in row.items() if key in known}
        self._known[folder_key(folder)] = Raised(**{**row, "folder": str(folder)})

    def keys(self) -> list[str]:
        """What tells the creatures apart."""
        return list(self._known)

    def take_over(self, others: "Records", join: Callable[..., dict]) -> None:
        """Have the creatures of ``others`` here as well, and save that.

        ``join`` gets the records of both by their keys, and gives those to keep.
        Folders of trials stay where they are.
        """
        self._known = join(self._known, others._known)
        trials = [*self._trials, str(others.home / "trials"), *others._trials]
        own = str(self.home / "trials")
        self._trials = [one for one in dict.fromkeys(trials) if one != own]
        if self._known:
            self.save()

    def save(self) -> None:
        """Write what is known now; one save after the other."""
        with self._file:
            self.take_in(self.changed())
            self.home.mkdir(parents=True, exist_ok=True)
            known = list(self._known.items())
            rows = {key: row for key, one in known if (row := _row(one))}
            more = {"trials": self._trials} if self._trials else {}
            write_json(self.home / FILE, {"creatures": list(rows.values()), **more})
            self._saved = Saved(_stamp(self.home / FILE), rows, tuple(self._trials))

    def work_folder(self, folder: str | Path) -> Path:
        """A folder of its own for the trial of a creature.

        One that had this name before keeps its folder.
        """
        others = [one for key, one in self._known.items() if key != folder_key(folder)]
        taken = {Path(one.works_in).name for one in others}
        mark = hashlib.sha256(folder_key(folder).encode()).hexdigest()[:8]
        name = f"{Path(folder).name}-{mark}"
        return self.home / "trials" / free_name(name, taken.__contains__)

    def is_work_folder(self, folder: str | Path) -> bool:
        """Whether ``folder`` is one that was made for a trial."""
        homes, home = [str(self.home / "trials"), *self._trials], Path(folder).parent
        if folder_key(home) in map(folder_key, homes):
            return True
        # A session knows its folder by the name that links lead to.
        return home.name == "trials" and file_key(home) in map(file_key, homes)


def _kind_of(one: Field) -> Callable[[Any], Any]:
    """What a field of a record is, as something that makes one of what was saved."""
    if one.default_factory is not MISSING:
        return one.default_factory
    return str if one.default is MISSING else type(one.default)


def _row(one: Raised | None) -> Row | None:
    """A record as it is saved, None when it says nothing about its creature."""
    row = (
        {}
        if one is None
        else {key: value for key, value in asdict(one).items() if value}
    )
    return row if len(row) > 1 else None


def _stamp(path: Path) -> Stamp:
    found = stat_of(path)
    return found and (found.st_ino, found.st_mtime_ns, found.st_size)


def folder_key(folder: str | Path) -> str:
    """What two spellings of one folder have in common."""
    return os.path.normcase(os.path.abspath(folder))


__all__ = [
    "ONE_AGAIN",
    "TEAMS",
    "WHOSE",
    "Raised",
    "Records",
    "is_team",
    "studio_folder",
    "folder_key",
]
