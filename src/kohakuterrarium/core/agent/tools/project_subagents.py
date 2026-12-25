"""The sub-agents that come with the folder an agent works in, and those of plugins."""

import asyncio
from dataclasses import replace
from pathlib import Path
from typing import Any

from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.subagent.project import read_project_subagents
from kohakuterrarium.modules.tool.origin import ToolOrigin
from kohakuterrarium.skills.discovery import project_folders
from kohakuterrarium.utils.limits import limits_of, under
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# ``name -> (config, origin)``, the notes for the user, and the plugins that failed.
_Found = tuple[
    dict[str, tuple[SubAgentConfig, ToolOrigin]], list[str], list[tuple[Any, Exception]]
]


class AgentProjectSubagentsMixin:
    """Keep them in step with the files and the enabled plugins.

    Those of the agent's config, or added while it runs, are its own: one of the
    project with the same name stays out. One of a project goes before one of a plugin.
    """

    config: Any
    config_notes: list[str]
    executor: Any
    registry: Any
    subagent_manager: Any

    def refresh_project_subagents(self) -> None:
        """Take in what is there now (requires blocking)."""
        self._take_subagents(self._find_subagents(self._subagent_givers()))

    async def follow_project_subagents(self) -> None:
        """Take in what changed since the last model request."""
        givers = self._subagent_givers()
        self._take_subagents(await asyncio.to_thread(self._find_subagents, givers))

    def _subagent_givers(self) -> list[Any]:
        plugins = getattr(self, "plugins", None)
        return [] if plugins is None else plugins.subagent_givers()

    def _find_subagents(self, givers: list[Any]) -> _Found:
        with under(limits_of(self)):
            folders: list[Path] = []
            if self.config.project_subagents:
                here = Path(self.executor._working_dir or Path.cwd())
                folders = project_folders(here, Path.home())
            found, failed = {}, []
            for plugin in givers:
                origin = ToolOrigin("plugin", plugin.name)
                try:
                    given = list(plugin.contribute_subagents(folders) or [])
                except Exception as error:  # noqa: BLE001 - told by the manager
                    failed.append((plugin, error))
                    continue
                found |= {one.name: (one, origin) for one in given}
            own, notes = read_project_subagents(folders)
            found |= {
                name: (one.config, ToolOrigin("project", one.file))
                for name, one in own.items()
            }
        return found, notes, failed

    def _take_subagents(self, found: _Found) -> None:
        there, notes, failed = found
        for plugin, error in failed:
            self.plugins.hook_failed(plugin, "contribute_subagents", error)
        installed: dict[str, SubAgentConfig] = self.__dict__.setdefault(
            "_project_subagents", {}
        )
        registry, wanted = self.registry, {}
        for name, (config, origin) in there.items():
            if registry.get_tool(name) is not None:
                notes.append(
                    f"The sub-agent {name!r} of {origin.label} is left out: a tool of "
                    "this creature has that name."
                )
            elif registry.get_subagent(name) is installed.get(name):
                tools = [one for one in config.tools if registry.get_tool(one)]
                wanted[name] = (replace(config, tools=tools), origin)
        gone = installed.keys() - wanted.keys()
        for name in gone:
            if registry.get_subagent(name) is installed.pop(name):
                self.subagent_manager.unregister(name)
        new = {
            name: one
            for name, one in wanted.items()
            if (installed.get(name), registry.get_subagent_origin(name)) != one
        }
        for name, (config, origin) in new.items():
            self.subagent_manager.register(config, origin=origin)
            installed[name] = config
        if gone or new:
            logger.info("Sub-agents of the project", new=[*new], gone=[*gone])
            self._refresh_prompt_for_tools()
        self._note_subagents(notes)

    def _note_subagents(self, notes: list[str]) -> None:
        """Keep ``notes`` with those of the config; the model hears what is new."""
        former = self.__dict__.get("_project_subagent_notes", [])
        if notes == former:
            return
        self._project_subagent_notes = notes
        self.config_notes[:] = [n for n in self.config_notes if n not in former] + notes
        news = [note for note in notes if note not in former]
        if news and self.__dict__.get("_consumer_task") is not None:
            text = "\n".join(f"[Sub-agents: {note}]" for note in news)
            self.add_slip(text, source="subagents", key="notes")


__all__ = ["AgentProjectSubagentsMixin"]
