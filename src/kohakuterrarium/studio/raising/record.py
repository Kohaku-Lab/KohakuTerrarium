"""Which sessions belong to the creatures that are being raised (requires blocking)."""

import hashlib
import os
import shutil
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from kohakuterrarium.studio.editors.utils_paths import free_name
from kohakuterrarium.utils.file.atomic import read_json, write_json

FILE = "raising.json"


def studio_folder(session_dir: str | Path) -> Path:
    """Where Studio keeps what belongs to the account of ``session_dir``."""
    return Path(session_dir).parent / "studio"


@dataclass
class Raised:
    """What Studio remembers of one creature; paths are of session files."""

    folder: str
    trial: str = ""
    keeper: str = ""
    # The state of its files that the trial was last loaded with.
    taken: str = ""
    # The turn of the trial up to which the keeper knows what was said.
    heard: int = 0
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
    # The session files of conversations that were started over or outlived it.
    ended: tuple[str, ...] = ()
    # The name its folder has now, once it was renamed.
    moved_to: str = ""


@dataclass
class Records:
    """The record of every creature, in one file per folder of sessions."""

    home: Path
    _known: dict[str, Raised] = field(default_factory=dict)
    # Other folders with trials, of an account whose creatures these were before.
    _trials: list[str] = field(default_factory=list)

    @classmethod
    def at(cls, session_dir: str | Path) -> "Records":
        """The records of the account whose sessions are in ``session_dir``."""
        home = studio_folder(session_dir)
        saved = read_json(home / FILE)
        saved = saved if isinstance(saved, dict) else {}
        rows = saved.get("creatures")
        kinds = {one.name: type(one.default) for one in fields(Raised)}
        kinds["folder"] = str
        known = [
            Raised(**{key: kinds[key](row[key]) for key in kinds.keys() & row.keys()})
            for row in rows or []
            if isinstance(row, dict) and row.get("folder")
        ]
        trials = [str(one) for one in saved.get("trials") or []]
        return cls(home, {_key(one.folder): one for one in known}, trials)

    def of(self, folder: str | Path) -> Raised:
        return self._known.setdefault(_key(folder), Raised(str(folder)))

    def rename(self, old: str | Path, new: str | Path) -> Raised:
        """The record goes along to ``new``; ``old`` says where it went."""
        moved = self._known.pop(_key(old), None) or Raised(str(old))
        moved.folder, moved.moved_to = str(new), ""
        moved.ended += self.of(new).ended
        self._known[_key(new)] = moved
        if _key(old) != _key(new):
            self._known[_key(old)] = Raised(str(old), moved_to=Path(new).name)
        return moved

    def sessions(self) -> dict[str, str]:
        """The folder of the creature for each session file that is kept."""
        return {
            path: one.folder
            for one in self._known.values()
            for path in (one.trial, one.keeper, *one.ended)
            if path
        }

    def under(self, folder: str | Path) -> list[Raised]:
        """The records of the creatures whose folders are in ``folder``."""
        home = _key(folder)
        return [
            one for one in self._known.values() if _key(Path(one.folder).parent) == home
        ]

    def forget(self, folder: str | Path) -> None:
        """Nothing is known of a creature there, but which conversations were tries."""
        one = self._known.pop(_key(folder), Raised(str(folder)))
        ended = tuple(filter(None, (*one.ended, one.trial, one.keeper)))
        if ended:
            self._known[_key(folder)] = Raised(str(folder), ended=ended)

    def keys(self) -> list[str]:
        """What tells the creatures apart."""
        return list(self._known)

    def take_over(self, others: "Records", join: Callable[..., dict]) -> None:
        """Have the creatures of ``others`` here as well, and save that.

        ``join`` gets the records of both by their keys, and gives those to keep.
        Folders of trials stay where they are.
        """
        ours, self._known = self._known, join(self._known, others._known)
        for key, one in self._known.items():
            if one.before_in and one is not ours.get(key):
                _copy(others.home / "before" / one.before_in, self.home / "before")
        trials = [*self._trials, str(others.home / "trials"), *others._trials]
        own = str(self.home / "trials")
        self._trials = [one for one in dict.fromkeys(trials) if one != own]
        if self._known:
            self.save()

    def save(self) -> None:
        self.home.mkdir(parents=True, exist_ok=True)
        rows = [
            {key: value for key, value in asdict(one).items() if value}
            for one in self._known.values()
        ]
        kept = [row for row in rows if len(row) > 1]
        more = {"trials": self._trials} if self._trials else {}
        write_json(self.home / FILE, {"creatures": kept, **more})

    def work_folder(self, folder: str | Path) -> Path:
        """A folder of its own for the trial of a creature.

        One that had this name before keeps its folder.
        """
        others = [one for key, one in self._known.items() if key != _key(folder)]
        taken = {Path(one.works_in).name for one in others}
        mark = hashlib.sha256(_key(folder).encode()).hexdigest()[:8]
        name = f"{Path(folder).name}-{mark}"
        return self.home / "trials" / free_name(name, taken.__contains__)

    def is_work_folder(self, folder: str | Path) -> bool:
        """Whether ``folder`` is one that was made for a trial."""
        homes = [str(self.home / "trials"), *self._trials]
        return _key(Path(folder).parent) in map(_key, homes)


def _copy(file: Path, folder: Path) -> None:
    """Bring a file, and what is held for it, into ``folder``."""
    for one in (file, file.with_suffix(".held.json")):
        if one.is_file():
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copy2(one, folder / one.name)


def _key(folder: str | Path) -> str:
    return os.path.normcase(os.path.abspath(folder))


__all__ = ["Raised", "Records", "studio_folder"]
