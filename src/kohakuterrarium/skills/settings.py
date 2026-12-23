"""Per-creature selection of user and project skill roots."""

from collections.abc import Sequence
from dataclasses import dataclass

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.deferred import deferred_module

yaml = deferred_module("ruamel.yaml")

_USER = {
    "kt": ".kohakuterrarium/skills",
    "claude": ".claude/skills",
    "agents": ".agents/skills",
}
_PROJECT = {**_USER, "kt": ".kt/skills"}
USER_SKILL_ROOTS = tuple(_USER.values())
PROJECT_SKILL_ROOTS = tuple(_PROJECT.values())


@dataclass(frozen=True)
class SkillRoots:
    user: tuple[str, ...] = USER_SKILL_ROOTS
    project: tuple[str, ...] = PROJECT_SKILL_ROOTS


def resolve_skill_roots(refs: Sequence[str] = ()) -> SkillRoots:
    """Select each scope from the nearest packaged config, then the user default."""
    try:
        written = (config_dir() / "skill-settings.yaml").read_text(encoding="utf-8")
    except FileNotFoundError:
        return SkillRoots()
    except (OSError, ValueError) as exc:
        raise ConfigError(f"Invalid skill-settings.yaml: {exc}") from exc
    try:
        data = yaml.YAML(typ="base", pure=True).load(written)
    except (ValueError, yaml.YAMLError) as exc:
        raise ConfigError(f"Invalid skill-settings.yaml: {exc}") from exc

    if not isinstance(data, dict) or not isinstance(data.get("skill_discovery"), dict):
        raise ConfigError("skill-settings.yaml: expected a skill_discovery mapping")
    table = data["skill_discovery"]
    selected = {}
    for ref in (*refs, "default"):
        if ref not in table:
            continue
        policy = table[ref]
        location = f"skill-settings.yaml: skill_discovery.{ref}"
        if not isinstance(policy, dict) or policy.keys() - {"user", "project"}:
            raise ConfigError(
                f"{location}: expected a mapping with user or project keys"
            )
        for scope, roots in (("user", _USER), ("project", _PROJECT)):
            if scope in selected or scope not in policy:
                continue
            names = policy[scope]
            if not isinstance(names, list) or not all(
                isinstance(name, str) and name in roots for name in names
            ):
                raise ConfigError(
                    f"{location}.{scope}: expected a list of {', '.join(roots)}"
                )
            selected[scope] = tuple(
                root for name, root in roots.items() if name in names
            )
        if len(selected) == 2:
            break
    return SkillRoots(**selected)
