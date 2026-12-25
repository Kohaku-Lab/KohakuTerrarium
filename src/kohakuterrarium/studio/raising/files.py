"""What is raised as files: how they are read, started and given another name."""

from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import KTError
from kohakuterrarium.studio.catalog.before_start import clock_times
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace
from kohakuterrarium.studio.node.sessions.start import start_creature
from kohakuterrarium.studio.raising.generations import Generations
from kohakuterrarium.studio.raising.needs import needs_of
from kohakuterrarium.studio.raising.record import is_team
from kohakuterrarium.studio.raising.team.files import TeamFiles
from kohakuterrarium.studio.raising.team.recipe import follow
from kohakuterrarium.studio.sessions.handles import Session


class CreatureFiles:
    """One creature: a folder with a config.

    Everything but what starts a session requires blocking.
    """

    team = False

    def __init__(self, folder: Path, workspace: str) -> None:
        self.folder = folder
        self.workspace = workspace
        self.generations = Generations(folder)

    def is_there(self) -> bool:
        return self.folder.is_dir()

    def rows(self) -> list[dict[str, str]]:
        """The members of a team; none for a creature."""
        return []

    def states(self) -> dict[str, str]:
        """A mark for each member of a team of what the files say of it; none here."""
        return {}

    def folders(self) -> list[Path]:
        """The folders that belong to it."""
        return [self.folder]

    def folder_of(self, creature: str = "") -> Path | None:
        """The folder with the config of ``creature``."""
        return self.folder

    def config_of(self, creature: str = "") -> AgentConfig:
        return load_agent_config(self.folder)

    def needs(self) -> list[dict[str, Any]]:
        return needs_of([self.folder])

    def times(self) -> list[dict[str, Any]]:
        """``{id, at}`` for each timer and schedule as if it was started now; none while
        the files cannot be read."""
        try:
            times = clock_times(load_agent_config(self.folder))
        except KTError:
            return []
        return [{"id": name, "at": at} for name, at in times.items()]

    def rename(self, name: str, description: str) -> Path:
        workspace = LocalWorkspace.open(self.workspace)
        folder = workspace.rename_creature(self.folder.name, name, description)
        follow(workspace.root_path, self.folder, folder)
        return folder

    async def start(self, service: Any, works_in: Path) -> Session:
        """Start its trial."""
        return await start_creature(
            service,
            config_path=str(self.folder),
            pwd=str(works_in),
            watched=True,
            comes_back=False,
            clock_rests=True,
        )

    async def start_copy(
        self, service: Any, folder: Path, works_in: Path, lacks: str = ""
    ) -> Session:
        """Start the copy of a generation in ``folder``, to be compared by what it
        answers and not by when it wakes; without the plugin ``lacks``."""
        config = load_agent_config(folder)
        config.triggers = []
        if lacks:
            config.plugins = [one for one in config.plugins if _name(one) != lacks]
        return await start_creature(
            service, config=config, pwd=str(works_in), watched=True, comes_back=False
        )


def _name(plugin: Any) -> str:
    return str(plugin.get("name") or "") if isinstance(plugin, dict) else str(plugin)


def files_of(folder: Path, workspace: str) -> CreatureFiles | TeamFiles:
    """The files of the creature or the team in ``folder``."""
    return (TeamFiles if is_team(folder) else CreatureFiles)(folder, workspace)


__all__ = ["CreatureFiles", "files_of"]
