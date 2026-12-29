"""User-level skill settings and context-free discovery."""

from pathlib import Path

import pytest
from fastapi import HTTPException

from kohakuterrarium import Agent
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.packages.resolve import package_ref
from kohakuterrarium.skills import discovery
from kohakuterrarium.skills.settings import resolve_skill_roots
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.api.routes.catalog.skills import list_skills, toggle_skill


@pytest.fixture
def settings():
    return config_dir() / "skill-settings.yaml"


@pytest.mark.parametrize(
    "name, relative",
    [("", "creatures/work"), ("pkg", "."), ("pkg", "creatures/my worker")],
)
def test_exact_package_refs(settings, tmp_path, name, relative):
    ref = package_ref(tmp_path / relative, {str(tmp_path.resolve()): name})
    settings.write_text(
        f'skill_discovery:\n  "{ref}": {{user: []}}\n', encoding="utf-8"
    )
    assert resolve_skill_roots([ref]).user == ()


@pytest.mark.parametrize("invalid", ["typo", "2025-02-30"])
def test_only_validate_applicable_entries(settings, invalid):
    settings.write_text(
        'skill_discovery:\n  default: {user: [kt]}\n  "@pkg/bad": {project: ['
        + invalid
        + "]}\n",
        encoding="utf-8",
    )
    assert resolve_skill_roots(["@pkg/good"]).user == (".kohakuterrarium/skills",)
    assert resolve_skill_roots().user == (".kohakuterrarium/skills",)
    with pytest.raises(ConfigError, match="@pkg/bad"):
        resolve_skill_roots(["@pkg/bad"])


async def test_initial_index_and_discovery_failure(settings, tmp_path):
    (tmp_path / "config.yaml").write_text(
        "name: example\ninput: {type: none}\n", encoding="utf-8"
    )
    root = Path.home() / ".claude/skills/first-index"
    root.mkdir(parents=True)
    (root / "SKILL.md").write_text(
        "---\nname: first-index\ndescription: sample\n---\nbody", encoding="utf-8"
    )
    agent = await Agent.build(
        tmp_path, llm=ScriptedLLM([]), io="headless", pwd=str(tmp_path)
    )
    assert "`first-index`" in agent.get_system_prompt()
    settings.write_text("skill_discovery: {default: {user: [typo]}}", encoding="utf-8")
    rebuilt = await Agent.build(
        tmp_path, llm=ScriptedLLM([]), io="headless", pwd=str(tmp_path)
    )
    assert rebuilt.skills.names() == []
    assert "first-index" not in rebuilt.get_system_prompt()


def test_invalid_config_directory(tmp_path, monkeypatch):
    file = tmp_path / "not-a-directory"
    file.touch()
    monkeypatch.setenv("KT_CONFIG_DIR", str(file))
    with pytest.raises(ConfigError, match="skill-settings.yaml"):
        resolve_skill_roots()


def test_scope_inheritance_order_and_no_excluded_scans(settings, tmp_path, monkeypatch):
    settings.write_text(
        """skill_discovery:
  default: {project: [agents], user: [kt]}
  "@p/base": {project: [claude], user: [agents]}
  "@p/work": {user: [claude, kt]}
  "@p/child": {project: []}
""",
        encoding="utf-8",
    )
    refs = ["@p/child", "@p/work", "@p/base"]
    assert resolve_skill_roots(refs[1:]).project == (".claude/skills",)
    assert resolve_skill_roots(["@other/work"]).project == (".agents/skills",)
    visited = []
    scan = discovery._scan_root

    def record(root, *, origin):
        visited.append(root)
        return scan(root, origin=origin)

    monkeypatch.setattr(discovery, "_scan_root", record)
    discovery.discover_skills(
        home=tmp_path, cwd=tmp_path / "repo", roots=resolve_skill_roots(refs)
    )
    assert visited == [
        tmp_path / ".kohakuterrarium/skills",
        tmp_path / ".claude/skills",
    ]


@pytest.mark.parametrize(
    "value",
    [
        "null",
        "{user: null}",
        "{user: [2025-02-30]}",
        "{project: kt}",
        "{user: [other]}",
        "{users: []}",
        "{project: [], project: [kt]}",
        "[",
    ],
)
def test_invalid_settings_fail_before_discovery(settings, value):
    settings.write_text(f"skill_discovery:\n  default: {value}\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="skill-settings.yaml"):
        discovery.discover_skills()


def test_disabled_roots_preserve_package_and_creature_skills(settings, tmp_path):
    settings.write_text(
        "skill_discovery: {default: {user: [], project: []}}", encoding="utf-8"
    )
    package = config_dir() / "packages" / "example"
    package.mkdir(parents=True)
    (package / "kohaku.yaml").write_text(
        "name: example\nskills: [{name: bundled, path: skills/bundled}]\n",
        encoding="utf-8",
    )
    for root in (package / "skills/bundled", tmp_path / "prompts/skills/local"):
        root.mkdir(parents=True)
        (root / "SKILL.md").write_text(
            f"---\nname: {root.name}\ndescription: example\n---\nbody", encoding="utf-8"
        )
    for declared, enabled in ((None, False), (["bundled"], True), (["*"], True)):
        skills = discovery.discover_skills(
            agent_path=tmp_path, declared_package_skills=declared
        )
        assert [(s.name, s.enabled) for s in skills] == [
            ("bundled", enabled),
            ("local", True),
        ]


def test_skills_in_the_folder_kt_is_told_to_use(tmp_path, monkeypatch):
    """What lies in ``KT_CONFIG_DIR`` is found, and counts more than the usual folder."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "elsewhere"))
    usual, named = Path.home() / ".kohakuterrarium", tmp_path / "elsewhere"
    for folder, names in ((usual, ("both", "usual")), (named, ("both", "named"))):
        (folder / "skills").mkdir(parents=True, exist_ok=True)
        for name in names:
            (folder / "skills" / f"{name}.md").write_text(folder.name, encoding="utf-8")
    found = {one.name: one.body for one in discovery.discover_skills(cwd=tmp_path)}
    assert found == {"both": "elsewhere", "usual": usual.name, "named": "elsewhere"}


async def test_catalog_default_and_saved_toggle(settings, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.home() / ".agents/skills/external"
    root.mkdir(parents=True)
    (root / "SKILL.md").write_text(
        "---\nname: external\ndescription: example\n---\nbody", encoding="utf-8"
    )
    assert (await toggle_skill("external", None))["enabled"] is False
    assert (await toggle_skill("external", None))["enabled"] is True
    settings.write_text(
        'skill_discovery:\n  default: {user: []}\n  "@p/work": {user: [agents]}\n',
        encoding="utf-8",
    )
    assert "external" not in [row["name"] for row in await list_skills(None)]
    with pytest.raises(HTTPException) as error:
        await toggle_skill("external", None)
    assert error.value.status_code == 404
    assert resolve_skill_roots().project == (
        ".kt/skills",
        ".claude/skills",
        ".agents/skills",
    )
