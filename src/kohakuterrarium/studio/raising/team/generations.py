"""The generations of a team: one holds its recipe and the files of every member.

A file of the folder of the recipe has a name below ``terrarium/``, one of a member the
name it has in the workspace, such as ``creatures/reader/config.yaml``. Only members whose
folder is in the workspace are kept. Everything requires blocking.
"""

import hashlib
import json
import os
import shutil
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConfigError, InvalidRequestError
from kohakuterrarium.studio.editors.creature_files import own_files
from kohakuterrarium.studio.editors.workspace.fs import creature_texts
from kohakuterrarium.studio.editors.yaml.creature import (
    InvalidConfig,
    load_creature_file,
    save_creature_merged,
)
from kohakuterrarium.studio.raising.generations import BACK, HAND, Generations
from kohakuterrarium.studio.raising.record import TEAMS, is_team
from kohakuterrarium.studio.raising.team.recipe import (
    NAMES,
    Member,
    body_of,
    change,
    entry_in,
    members_in,
    put_back_entry,
    read_recipe,
    recipe_file,
)
from kohakuterrarium.utils.file.atomic import remove_file

# The folder of the recipe, in the names of the files.
OWN = "terrarium/"


class TeamGenerations(Generations):
    """Those of the team whose recipe is in the folder ``creature``."""

    def __init__(self, creature: Path) -> None:
        super().__init__(creature)
        self.workspace = creature.parent.parent

    # ── who is in it ─────────────────────────────────────────────

    def members(self, key: str = "") -> list[Member]:
        """The members of one, "" for the present ones; none while it cannot be read."""
        file = recipe_file(self.folder(key) / OWN if key else self.creature)
        try:
            return members_in(read_recipe(file), self.creature)
        except (ConfigError, OSError, ValueError):
            return []

    def home_of(self, member: Member) -> str:
        """How the names of the files of a member begin; "" when they are not kept."""
        if member.folder is None:
            return ""
        for home, name in ((self.creature, OWN), (self.workspace, "")):
            if member.folder != home and member.folder.is_relative_to(home):
                return f"{name}{member.folder.relative_to(home).as_posix()}/"
        return ""

    def states(self) -> dict[str, str]:
        """A mark for each member of what the files say of it, by its name.

        What lies beside the recipe may be used by any of them.
        """
        files, members = self.files(), self.members()
        homes = {one.name: self.home_of(one) for one in members}
        recipes = {OWN + name for name in NAMES}
        told = {name: _digest(file) for name, file in files.items()}
        beside = {
            name: mark
            for name, mark in told.items()
            if name.startswith(OWN)
            and name not in recipes
            and not any(home and name.startswith(home) for home in homes.values())
        }
        found = {}
        for one in members:
            home = homes[one.name]
            own = {n: mark for n, mark in told.items() if home and n.startswith(home)}
            said = json.dumps(
                [one.about_itself, own, beside], sort_keys=True, default=str
            )
            found[one.name] = hashlib.sha256(said.encode()).hexdigest()[:16]
        return found

    # ── its files ────────────────────────────────────────────────

    def files(self, key: str = "") -> dict[str, Path]:
        if key:
            return _below(self.folder(key))
        found = {OWN + name: file for name, file in _below(self.creature).items()}
        for home in filter(None, map(self.home_of, self.members())):
            if not home.startswith(OWN):
                files = _below(self.workspace / home)
                found |= {home + name: file for name, file in files.items()}
        return found

    def place(self, name: str) -> Path:
        if name.startswith(OWN):
            return self.creature / name.removeprefix(OWN)
        return self.workspace / name

    def state(self) -> str:
        told = hashlib.sha256()
        for name, file in self.files().items():
            told.update(f"{name}\0{_digest(file)}\0".encode())
        return told.hexdigest()[:16]

    def _is_blank(self) -> bool:
        self._recipe("")
        for one in self.members():
            if self.home_of(one):
                creature_texts(one.folder)
        return False

    def _texts(self, key: str) -> tuple[dict[str, Any], dict[str, str]]:
        return self._recipe(key), {}

    def _recipe(self, key: str) -> dict[str, Any]:
        """The recipe of one; raises :class:`InvalidConfig`."""
        home = self.folder(key) / OWN if key else self.creature
        try:
            return dict(read_recipe(recipe_file(home)))
        except (ConfigError, OSError) as exc:
            raise InvalidConfig(str(exc)) from exc

    def _told_apart(self, name: str) -> bool:
        return False

    # ── comparing and going back ─────────────────────────────────

    def changed(self, key: str, since: str | None = None) -> dict[str, Any]:
        """Also ``members``: ``{name, change}`` for each that was ``added``, ``removed``
        or ``changed``, or only ``wired``: its place in the team is another one."""
        found = super().changed(key, since)
        before = found["before"]["id"]
        was = self._by_name(before) if before is not None else {}
        now = self._by_name(key)
        rows = []
        for name in dict.fromkeys((*was, *now)):
            if name not in was or name not in now:
                rows.append(
                    {"name": name, "change": "added" if name in now else "removed"}
                )
                continue
            homes = [self.home_of(one[name]) for one in (was, now)]
            other = any(
                home and file.startswith(home)
                for home in homes
                for file in found["files"]
            )
            if other or was[name].about_itself != now[name].about_itself:
                rows.append({"name": name, "change": "changed"})
            elif was[name].entry != now[name].entry:
                rows.append({"name": name, "change": "wired"})
        return {**found, "members": rows}

    def _by_name(self, key: str) -> dict[str, Member]:
        return {one.name: one for one in self.members(key)}

    def _remove(self, file: Path) -> None:
        """A folder of a member goes with its last file."""
        remove_file(file)
        for folder in file.parents:
            if folder in (self.creature, self.workspace) or any(folder.iterdir()):
                return
            folder.rmdir()

    def go_back(self, key: str) -> None:
        """Make the team what it was in ``key``, and all who were in it then; its name
        stays.

        A creature that joined later leaves the team and keeps its files.
        """
        before = self.files(key)
        self.keep(HAND, unreadable=True)
        name = self._name()
        homes = [OWN, *filter(None, map(self.home_of, self.members(key)))]
        now = {
            name: file
            for name, file in self.files().items()
            if any(name.startswith(home) for home in homes)
        }
        self._make(before, now)
        if name and name != self._name():
            change(self.creature, lambda body: body.update(name=name))
        self.keep(BACK, self._why(key))

    def _name(self) -> str:
        try:
            return str(self._recipe("").get("name") or "")
        except InvalidConfig:
            return self.creature.name

    def go_back_with(self, key: str, member: str) -> None:
        """Make one member what it was in ``key``: its own files and what the recipe says
        of it. The others stay, and so does its place in the team."""
        was = self._by_name(key).get(member)
        if was is None:
            raise InvalidRequestError(f"{member!r} was not in the team then")
        self.keep(HAND, unreadable=True)
        if home := self.home_of(was):
            before, now = (
                {name: file for name, file in files.items() if name.startswith(home)}
                for files in (self.files(key), _whole(home, self.place(home)))
            )
            self._make(before, now)
        then = body_of(load_creature_file(recipe_file(self.folder(key) / OWN)))
        entry = _plain(entry_in(then, member))
        change(self.creature, lambda body: put_back_entry(body, entry))
        self.keep(BACK, self._why(key))

    def copy_to(self, key: str, place: Path) -> Path:
        """A workspace of its own in ``place`` with the team as it was in ``key``; the
        folder of its recipe."""
        if place.exists():
            shutil.rmtree(place)
        team = place / TEAMS / self.creature.name
        for name, file in self.files(key).items():
            own = name.startswith(OWN)
            target = team / name.removeprefix(OWN) if own else place / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, target)
        members = self.members(key)
        taken = {one.folder: self.home_of(one) for one in members if self.home_of(one)}
        change(team, lambda body: self._name_copies(body, members, team, place))
        for folder, home in taken.items():
            if not home.startswith(OWN):
                _keep_base(folder, place / home, taken)
        return team

    def _name_copies(
        self, body: dict[str, Any], members: list[Member], team: Path, place: Path
    ) -> None:
        """Have a recipe name the copies of its members, and by their whole place those
        that were not copied."""
        for one in members:
            if one.folder is None or (entry := entry_in(body, one.name)) is None:
                continue
            home = self.home_of(one)
            if home.startswith(OWN):
                continue
            ref = str(entry.get("base_config") or entry.get("config") or "")
            if home:
                ref = Path(os.path.relpath(place / home, team)).as_posix()
            elif not ref.startswith("@"):
                ref = one.folder.as_posix()
            entry.pop("config", None)
            entry["base_config"] = ref


def generations_of(folder: Path) -> Generations:
    """Those of the creature or the team in ``folder``."""
    return TeamGenerations(folder) if is_team(folder) else Generations(folder)


def _keep_base(folder: Path, copied: Path, taken: Mapping[Path, str]) -> None:
    """Have the copy of a creature descend from what ``folder`` descends from."""
    config = next((copied / one for one in ("config.yaml", "config.yml")), copied)
    if not config.is_file():
        return
    base = load_creature_file(config).get("base_config")
    if not isinstance(base, str) or not base or base.startswith("@"):
        return
    target = Path(os.path.normpath(folder / base))
    if target not in taken and target.is_dir():
        save_creature_merged(config, {"base_config": target.as_posix()})


def _below(folder: Path) -> dict[str, Path]:
    return {file.relative_to(folder).as_posix(): file for file in own_files(folder)}


def _whole(home: str, folder: Path) -> dict[str, Path]:
    return {home + name: file for name, file in _below(folder).items()}


def _digest(file: Path) -> str:
    try:
        return hashlib.sha256(file.read_bytes()).hexdigest()
    except OSError:
        return "-"


def _plain(value: Any) -> Any:
    """``value`` without what belongs to the file it was read from."""
    if isinstance(value, dict):
        return {key: _plain(one) for key, one in value.items()}
    if isinstance(value, list):
        return [_plain(one) for one in value]
    return value


__all__ = ["OWN", "TeamGenerations", "generations_of"]
