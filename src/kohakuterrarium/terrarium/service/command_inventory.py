"""Runtime command and skill inventory for interactive clients."""

from dataclasses import dataclass, field
from typing import Any, Literal

from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.limits import limits_of

translations = deferred("kohakuterrarium.builtins.command_words:translations")


@dataclass(frozen=True)
class RuntimeCommand:
    """Serializable user command metadata for interactive clients."""

    name: str
    aliases: tuple[str, ...]
    description: str
    source: str
    origin: str | None
    description_i18n: dict[str, str] = field(default_factory=dict)
    type: Literal["command"] = "command"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "aliases": list(self.aliases),
            "description": self.description,
            "source": self.source,
            "origin": self.origin,
            "description_i18n": dict(self.description_i18n),
        }


@dataclass(frozen=True)
class RuntimeSkill:
    """Serializable skill metadata for interactive clients."""

    name: str
    description: str
    source: str
    enabled: bool
    invocation_blocked: bool
    user_invocable: bool = True
    description_i18n: dict[str, str] = field(default_factory=dict)
    type: Literal["skill"] = "skill"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "source": self.source,
            "enabled": self.enabled,
            "invocation_blocked": self.invocation_blocked,
            "user_invocable": self.user_invocable,
            "description_i18n": dict(self.description_i18n),
        }


@dataclass(frozen=True)
class RuntimeCommandInventory:
    """Point-in-time command and skill inventory for one live creature."""

    commands: tuple[RuntimeCommand, ...]
    skills: tuple[RuntimeSkill, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "commands": [entry.to_dict() for entry in self.commands],
            "skills": [entry.to_dict() for entry in self.skills],
        }


def _command_source(provenance: Any) -> str:
    if provenance is None:
        return "runtime"
    source = getattr(provenance, "source", "runtime")
    value = getattr(source, "value", source)
    return str(value or "runtime")


def _command_origin(provenance: Any) -> str | None:
    origin = getattr(provenance, "origin", None)
    return str(origin) if origin is not None else None


def _skill_description_i18n(skill: Any) -> dict[str, str]:
    frontmatter = getattr(skill, "frontmatter", None)
    if not isinstance(frontmatter, dict):
        return {}
    raw = frontmatter.get("description_i18n")
    if not isinstance(raw, dict):
        return {}
    localized: dict[str, str] = {}
    for locale, text in raw.items():
        if not isinstance(locale, str) or not isinstance(text, str):
            continue
        key = locale.strip()
        value = text.strip()
        if key and value:
            localized[key] = value
    return localized


def build_command_inventory(agent: Any) -> RuntimeCommandInventory:
    """The commands and skills a client offers for a creature.

    Without the commands that a limited account cannot run.
    """
    commands = agent.list_user_commands()
    provenance = getattr(agent, "_user_command_provenance", {}) or {}
    command_entries = tuple(
        RuntimeCommand(
            name=name,
            aliases=tuple(getattr(command, "aliases", ()) or ()),
            description=str(getattr(command, "description", "") or ""),
            source=_command_source(provenance.get(name)),
            origin=_command_origin(provenance.get(name)),
            description_i18n=translations(getattr(command, "description", "") or ""),
        )
        for name, command in sorted(commands.items())
        if limits_of(agent) is None or not getattr(command, "closed_to_limited", False)
    )

    registry = getattr(agent, "skills", None)
    skills = registry.all() if registry is not None else []
    skill_entries = tuple(
        RuntimeSkill(
            name=skill.name,
            description=skill.description,
            source=skill.origin or "runtime",
            enabled=bool(skill.enabled),
            invocation_blocked=bool(skill.invocation_blocked),
            user_invocable=bool(getattr(skill, "user_invocable", True)),
            description_i18n=_skill_description_i18n(skill),
        )
        for skill in sorted(skills, key=lambda item: item.name)
    )
    return RuntimeCommandInventory(commands=command_entries, skills=skill_entries)
