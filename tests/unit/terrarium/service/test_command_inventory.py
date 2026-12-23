"""Tests for the live command and skill inventory boundary."""

import json
from dataclasses import dataclass
from types import SimpleNamespace

from kohakuterrarium.builtins.user_commands import list_builtin_user_commands
from kohakuterrarium.terrarium.service.command_inventory import build_command_inventory
from kohakuterrarium.builtins.plugins.goal.plugin import GoalCommand


@dataclass
class _FakeCommand:
    description: str = "Run the command"
    aliases: tuple[str, ...] = ()


@dataclass
class _FakeSkill:
    name: str
    description: str = "Use the skill"
    origin: str = "project"
    enabled: bool = True
    invocation_blocked: bool = False
    frontmatter: dict | None = None


class _FakeSkillRegistry:
    def __init__(self, *skills: _FakeSkill) -> None:
        self._skills = {skill.name: skill for skill in skills}

    def all(self) -> list[_FakeSkill]:
        return list(self._skills.values())


class _FakeAgent:
    def __init__(
        self,
        commands: dict[str, _FakeCommand] | None = None,
        skills: _FakeSkillRegistry | None = None,
    ) -> None:
        self._commands = commands or {}
        self.skills = skills or _FakeSkillRegistry()
        self._user_command_provenance = {
            name: SimpleNamespace(source="plugin", origin="demo")
            for name in self._commands
        }

    def list_user_commands(self) -> dict[str, _FakeCommand]:
        return dict(self._commands)


def test_inventory_is_serializable_and_describes_commands_aliases_and_skills():
    agent = _FakeAgent(
        commands={"status": _FakeCommand(aliases=("info",))},
        skills=_FakeSkillRegistry(_FakeSkill("review")),
    )

    inventory = build_command_inventory(agent).to_dict()

    assert inventory == {
        "commands": [
            {
                "name": "status",
                "aliases": ["info"],
                "description": "Run the command",
                "source": "plugin",
                "origin": "demo",
                "description_i18n": {},
            }
        ],
        "skills": [
            {
                "name": "review",
                "description": "Use the skill",
                "source": "project",
                "enabled": True,
                "invocation_blocked": False,
                "description_i18n": {},
            }
        ],
    }
    json.dumps(inventory)


def test_a_built_in_command_is_described_in_the_languages_of_the_page():
    ours, theirs = GoalCommand(), _FakeCommand(description="Goals of another package")
    agent = _FakeAgent(commands={"goal": ours, "goals": theirs})

    goal, goals = build_command_inventory(agent).to_dict()["commands"]

    assert goal["description_i18n"]["zh-TW"].startswith("管理持久化目標驅動")
    assert set(goal["description_i18n"]) == {"zh-TW", "zh-CN", "ja", "de", "ko"}
    assert goals["description_i18n"] == {}


def test_skill_description_i18n_survives_into_inventory():
    agent = _FakeAgent(
        skills=_FakeSkillRegistry(
            _FakeSkill(
                "review",
                frontmatter={
                    "description": "Use the skill",
                    "description_i18n": {
                        "zh-CN": "使用该技能",
                        "zh-TW": "使用該技能",
                    },
                },
            )
        )
    )

    skill = build_command_inventory(agent).to_dict()["skills"][0]

    assert skill["description"] == "Use the skill"
    assert skill["description_i18n"] == {
        "zh-CN": "使用该技能",
        "zh-TW": "使用該技能",
    }


def test_skill_description_i18n_ignores_malformed_values():
    agent = _FakeAgent(
        skills=_FakeSkillRegistry(
            _FakeSkill("not-a-map", frontmatter={"description_i18n": "使用该技能"}),
            _FakeSkill("list", frontmatter={"description_i18n": ["zh-CN"]}),
            _FakeSkill(
                "mixed",
                frontmatter={
                    "description_i18n": {
                        "zh-CN": " 使用该技能 ",
                        " zh-TW ": "使用該技能",
                        "": "empty key",
                        "ja": "   ",
                        "de": 3,
                        "ko": None,
                    }
                },
            ),
        )
    )

    skills = {
        entry["name"]: entry
        for entry in build_command_inventory(agent).to_dict()["skills"]
    }

    assert skills["not-a-map"]["description_i18n"] == {}
    assert skills["list"]["description_i18n"] == {}
    assert skills["mixed"]["description_i18n"] == {
        "zh-CN": "使用该技能",
        "zh-TW": "使用該技能",
    }


def test_skill_without_frontmatter_gets_empty_localized_descriptions():
    skill = SimpleNamespace(
        name="plain",
        description="Use the skill",
        origin="project",
        enabled=True,
        invocation_blocked=False,
    )
    agent = _FakeAgent(skills=_FakeSkillRegistry(skill))

    entry = build_command_inventory(agent).to_dict()["skills"][0]

    assert entry["description_i18n"] == {}


# The frontend guard in
# src/kohakuterrarium-frontend/src/platform/i18n/i18n.test.js mirrors these names (plus
# the /goal command contributed by the built-in goal plugin).
_BUILTIN_COMMAND_NAMES = {
    "branch",
    "btw",
    "channels",
    "clear",
    "compact",
    "drives",
    "edit",
    "env",
    "exit",
    "fork",
    "help",
    "jobs",
    "model",
    "module",
    "memory",
    "plugin",
    "regen",
    "repair-images",
    "settings",
    "skill",
    "spawn",
    "start",
    "status",
    "stop",
    "system_prompt",
    "tool_options",
    "triggers",
    "unsent",
    "workspace",
}


def test_builtin_command_names_match_the_frozen_set():
    assert sorted(list_builtin_user_commands()) == sorted(_BUILTIN_COMMAND_NAMES)


def test_goal_plugin_command_name_is_pinned():
    command = GoalCommand()
    assert command.name == "goal"
    assert list(getattr(command, "aliases", ()) or ()) == []
