"""Give the creatures of an engine the MCP servers of the project they work in."""

from typing import Any, TypeVar

from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.hypha.place import files_node
from kohakuterrarium.utils.deferred import deferred

servers_for = deferred(
    "kohakuterrarium.studio.persistence.projects.servers:servers_for"
)
projects_in = deferred("kohakuterrarium.studio.persistence.projects.store:projects_in")
records_in = deferred("kohakuterrarium.studio.persistence.projects.store:records_in")

E = TypeVar("E")


def follow_projects(engine: E) -> E:
    """Have the creatures of ``engine`` get the servers of their projects.

    A worker of a laboratory knows the projects its host told it, any other process
    reads those of its account. Returns the engine.
    """

    def servers(agent: Any) -> list[dict[str, Any]]:
        told = engine.settings_of_host
        records = told.projects if told else records_in(projects_in(engine.data_dir))
        hands = hands_of(agent)
        node = files_node("", hands.place.base if hands else "")
        folder = hands.folder if hands else agent.workspace.get()
        return servers_for(records, node, str(folder or ""))

    engine.project_servers = servers
    return engine


__all__ = ["follow_projects"]
