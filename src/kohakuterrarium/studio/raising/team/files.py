"""A team as files: its recipe, and the folders of its members in the workspace."""

from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.load import build_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import ConflictError, InvalidRequestError, KTError
from kohakuterrarium.studio.catalog.before_start import clock_times
from kohakuterrarium.studio.editors.utils_paths import sanitize_name
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace
from kohakuterrarium.studio.editors.workspace.manifest import list_creature
from kohakuterrarium.studio.node.sessions.start import start_terrarium
from kohakuterrarium.studio.raising.needs import needs_of
from kohakuterrarium.studio.raising.record import TEAMS
from kohakuterrarium.studio.raising.team.generations import TeamGenerations
from kohakuterrarium.studio.raising.team.recipe import (
    Member,
    change,
    follow,
    recipe_file,
    rename_entry,
)
from kohakuterrarium.studio.sessions.handles import Session
from kohakuterrarium.terrarium.config import load_terrarium_config
from kohakuterrarium.terrarium.recipe.again import entries_of
from kohakuterrarium.utils.file.atomic import replace_file


class TeamFiles:
    """The same as :class:`~kohakuterrarium.studio.raising.files.CreatureFiles` for a team.

    Everything but what starts a session requires blocking.
    """

    team = True

    def __init__(self, folder: Path, workspace: str) -> None:
        self.folder = folder
        self.workspace = workspace
        self.generations = TeamGenerations(folder)

    def is_there(self) -> bool:
        return recipe_file(self.folder).is_file()

    def members(self) -> list[Member]:
        return self.generations.members()

    def rows(self) -> list[dict[str, str]]:
        """``{name, folder, creature, ref}`` of each member: where its config lies, its
        name in the workspace when it is one of there, and what the recipe calls it."""
        rows = []
        for one in self.members():
            own = one.folder is not None and one.folder.parent == self._creatures
            rows.append(
                {
                    "name": one.name,
                    "folder": str(one.folder or ""),
                    "creature": one.folder.name if own else "",
                    "ref": str(one.entry.get("base_config") or ""),
                }
            )
        return rows

    @property
    def _creatures(self) -> Path:
        return Path(self.workspace) / "creatures"

    def states(self) -> dict[str, str]:
        return self.generations.states()

    def folders(self) -> list[Path]:
        """That of the recipe, and those of the members in the workspace."""
        homes = (self.generations.home_of(one) for one in self.members())
        return [self.folder, *(self.generations.place(one) for one in homes if one)]

    def folder_of(self, creature: str = "") -> Path | None:
        """The folder with the config of a member, that of the first one without a name;
        None for a member that is written in the recipe alone."""
        return _named(creature, self.members()).folder

    def config_of(self, creature: str = "") -> AgentConfig:
        entry = _named(creature, entries_of(load_terrarium_config(self.folder)))
        return build_agent_config(entry.config_data, entry.base_dir, place=entry.place)

    def needs(self) -> list[dict[str, Any]]:
        folders = [one.folder for one in self.members() if one.folder is not None]
        return needs_of(folders, recipe_file(self.folder))

    def times(self) -> list[dict[str, Any]]:
        """``{id, at, creature}`` for each timer and schedule of a member."""
        found = []
        try:
            for one in entries_of(load_terrarium_config(self.folder)):
                config = build_agent_config(one.config_data, one.base_dir)
                times = clock_times(config).items()
                found += [{"id": k, "at": at, "creature": one.name} for k, at in times]
        except (KTError, OSError, ValueError):
            return []
        return found

    def rename(self, name: str, description: str) -> Path:
        """Give the team another name; its members keep theirs."""
        target = self.folder.with_name(sanitize_name(name))
        if target != self.folder:
            if target.exists() and not target.samefile(self.folder):
                raise FileExistsError(f"There is a team {name} already")
            root = Path(self.workspace)
            replace_file(self.folder, target)
            list_creature(root, self.folder.name, listed=False, kind=TEAMS)
            list_creature(root, name, kind=TEAMS)
        said = {"name": name} | ({"description": description} if description else {})
        change(target, lambda body: body.update(said))
        return target

    def rename_member(self, old: str, new: str, description: str) -> Path | None:
        """Give a member another name, and its folder in the workspace too; its folder."""
        names = {one.name for one in self.members()}
        if new != old and new in names:
            raise ConflictError(f"The team has a member {new} already")
        folder = self.folder_of(old)
        if folder is not None and folder.parent == self._creatures:
            was, workspace = folder, LocalWorkspace.open(self.workspace)
            folder = workspace.rename_creature(folder.name, new, description)
            follow(workspace.root_path, was, folder)
        change(self.folder, lambda body: rename_entry(body, old, new))
        return folder

    async def start(self, service: Any, works_in: Path) -> Session:
        return await self.start_copy(service, self.folder, works_in)

    async def start_copy(
        self, service: Any, folder: Path, works_in: Path, lacks: str = ""
    ) -> Session:
        """Start the team whose recipe is in ``folder``; no clock wakes a member."""
        if lacks:
            raise InvalidRequestError(
                "Only a creature by itself is tried without a plugin"
            )
        if not entries_of(load_terrarium_config(folder)):
            raise InvalidRequestError("The team has no member yet")
        return await start_terrarium(
            service,
            config_path=str(folder),
            pwd=str(works_in),
            watched=True,
            comes_back=False,
            clock_rests=True,
        )


def _named(name: str, members: list[Any]) -> Any:
    """The member of that name, the first one without a name."""
    found = [one for one in members if not name or one.name == name]
    if not found:
        names = ", ".join(one.name for one in members)
        raise InvalidRequestError(
            f"The team has no member {name!r}. It has: {names or 'none'}"
        )
    return found[0]


__all__ = ["TeamFiles"]
