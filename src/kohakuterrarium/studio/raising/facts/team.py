"""What the recipe of a team says: who is in it and how they talk (requires blocking)."""

from typing import Any

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.output_wiring import ROOT_TARGET
from kohakuterrarium.errors import KTError
from kohakuterrarium.studio.editors.workspace.fs import creature_texts
from kohakuterrarium.studio.raising.team.files import TeamFiles
from kohakuterrarium.studio.raising.team.recipe import (
    Member,
    listed_channels,
    read_recipe,
    recipe_file,
)


def team_facts(files: TeamFiles) -> dict[str, Any]:
    """``{name, description, members, channels, wires}``.

    A channel has who ``listens`` and who ``sends``; a wire takes the answer of one
    member (``from``) to another (``to``).
    """
    body = read_recipe(recipe_file(files.folder))
    members = files.members()
    configs = {one.name: _config(files, one.name) for one in members}
    first = next((one.name for one in members if one.entry.get("privileged")), None)
    root = first or next(iter(configs), "")
    declared = body.get("channels")
    declared = declared if isinstance(declared, dict) else {}
    heard = {one.name: listed_channels(one.entry, "listen") for one in members}
    said = {one.name: listed_channels(one.entry, "can_send") for one in members}
    # Another member's own channel is a way to that member, which every team has.
    names = dict.fromkeys(
        name
        for name in (*declared, *_all(heard), *_all(said))
        if name in declared or name not in heard
    )
    return {
        "name": str(body.get("name") or files.folder.name),
        "description": str(body.get("description") or ""),
        "members": [_about(one, configs[one.name]) for one in members],
        "channels": [
            {
                "name": name,
                "description": _description(declared.get(name)),
                "listens": [one for one, there in heard.items() if name in there],
                "sends": [one for one, there in said.items() if name in there],
            }
            for name in names
        ],
        "wires": [
            {
                "from": name,
                "to": root if to == ROOT_TARGET and to not in configs else to,
            }
            for name, config in configs.items()
            for to in dict.fromkeys(
                one.to for one in (config.output_wiring if config else ())
            )
        ],
    }


def _config(files: TeamFiles, name: str) -> AgentConfig | None:
    """What a member comes to with its entry; None while that cannot be read."""
    try:
        return files.config_of(name)
    except (KTError, OSError, ValueError):
        return None


def _about(member: Member, config: AgentConfig | None) -> dict[str, Any]:
    """What it is for, and how many ``parts`` it has: tools, sub-agents and the like;
    None while its config cannot be read."""
    said, parts = member.entry.get("description"), None
    if config is not None:
        said = said or _written(member)
        kinds = (config.tools, config.subagents, config.plugins, config.mcp_servers)
        parts = sum(len(there or ()) for there in kinds)
    return {"name": member.name, "description": str(said or ""), "parts": parts}


def _written(member: Member) -> str:
    if member.folder is None:
        return ""
    return str(creature_texts(member.folder)[0].get("description") or "")


def _description(said: Any) -> str:
    return str((said.get("description") if isinstance(said, dict) else said) or "")


def _all(lists: dict[str, list[str]]) -> list[str]:
    return [name for there in lists.values() for name in there]


__all__ = ["team_facts"]
