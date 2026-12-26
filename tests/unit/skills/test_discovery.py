"""Discovered resource directories remain anchored after working-directory changes."""

import re
from pathlib import Path

import pytest

from kohakuterrarium.hosting.on_phone.installed import SKILLS
from kohakuterrarium.skills.discovery import discover_skills, load_skill_from_path
from kohakuterrarium.skills.registry import Skill
from kohakuterrarium.skills.settings import APP_SKILLS


@pytest.mark.parametrize(
    "relative_file", ["skills/review/SKILL.md", "skills/review.md"]
)
def test_relative_source_keeps_original_resource_directory(
    tmp_path, monkeypatch, relative_file
):
    source = tmp_path / relative_file
    source.parent.mkdir(parents=True)
    source.write_text("---\nname: review\n---\nRead YYY.md.\n", encoding="utf-8")
    (source.parent / "YYY.md").write_text("skill resource", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    skill = load_skill_from_path(Path(relative_file), origin="user")
    elsewhere = tmp_path / "other-project"
    elsewhere.mkdir()
    (elsewhere / "YYY.md").write_text("wrong resource", encoding="utf-8")
    monkeypatch.chdir(elsewhere)
    assert skill.base_dir == source.parent.resolve()
    assert (skill.base_dir / "YYY.md").read_text(encoding="utf-8") == "skill resource"


def test_the_descriptions_in_other_languages_are_kept(tmp_path):
    source = tmp_path / "SKILL.md"
    source.write_text(
        "---\nname: review\ndescription: Review the change\n"
        "description_i18n:\n  zh-CN: 审查改动\n  zh-TW: 審查改動\n---\nRead the diff.\n",
        encoding="utf-8",
    )
    skill = load_skill_from_path(source, origin="user")
    assert skill.description == "Review the change"
    assert skill.frontmatter["description_i18n"] == {
        "zh-CN": "审查改动",
        "zh-TW": "審查改動",
    }


def test_skills_of_the_whole_repository_with_a_head_that_is_no_yaml(tmp_path):
    """From the root of the repository down to the working folder; the nearest counts."""
    home, repo = tmp_path / "home", tmp_path / "repo"
    here = repo / "web"
    files = {
        # No YAML, as people write it all the same.
        repo
        / ".claude/skills/part.md": (
            "---\nargument-hint: [name] [kind]\ndescription: A part\n---\nMake it."
        ),
        repo
        / ".claude/skills/tidy/SKILL.md": (
            "---\ndisable-model-invocation: true\n---\nTidy all."
        ),
        repo / ".claude/skills/release.md": "# Release\nPublish it.",
        here / ".claude/skills/release.md": "Publish the page.",
        tmp_path / ".claude/skills/outside.md": "Not of this repository.",
    }
    for file, text in files.items():
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
    (repo / ".git").mkdir()

    found = {skill.name: skill for skill in discover_skills(cwd=here, home=home)}

    assert set(found) == {"part", "tidy", "release"}
    assert found["release"].body == "Publish the page."
    assert found["tidy"].invocation_blocked and found["tidy"].user_invocable
    assert found["part"].description == "A part"
    assert found["tidy"].description == "Tidy all."


@pytest.mark.parametrize(
    ("body", "typed", "read"),
    [
        ("Fix $0, then $1.", "12 'very high'", "Fix 12, then very high."),
        ("Fix $ARGUMENTS[1] of $ARGUMENTS.", "a b", "Fix b of a b."),
        ("Costs $5 and \\$0.", "a", "Costs $5 and $0."),
        ("Go to $place in $placement.", "Rome", "Go to Rome in $placement."),
        ("$ARGUMENTS", "it's C:\\new $0", "it's C:\\new $0"),
        ("In ${CLAUDE_SKILL_DIR}/x.py", "", "In {folder}/x.py"),
    ],
)
def test_the_words_behind_a_skill_stand_in_their_places(tmp_path, body, typed, read):
    skill = Skill("one", "", body, base_dir=tmp_path, arguments=["place"])
    said = skill.render_body(typed).rpartition("\n\n")[2]
    assert said == read.replace("{folder}", tmp_path.as_posix())


def test_an_app_brings_a_skill_that_one_of_the_user_replaces(tmp_path, monkeypatch):
    """What the phone can do reaches every creature there, without being asked for."""
    home = tmp_path / "home"
    here = {"cwd": tmp_path, "home": home}
    monkeypatch.delenv(APP_SKILLS, raising=False)
    assert "android" not in {skill.name for skill in discover_skills(**here)}
    monkeypatch.setenv(APP_SKILLS, str(SKILLS))
    (skill,) = discover_skills(**here)
    assert (skill.name, skill.enabled) == ("android", True)
    own = home / ".kohakuterrarium/skills/android/SKILL.md"
    own.parent.mkdir(parents=True)
    own.write_text("---\nname: android\n---\nMine.\n", encoding="utf-8")
    assert discover_skills(**here)[-1].body.strip() == "Mine."


def test_the_code_a_phone_skill_shows_is_python():
    body = load_skill_from_path(SKILLS / "android/SKILL.md", origin="app").body
    blocks = re.findall(r"```python\n(.*?)```", body, re.S)
    assert blocks
    for block in blocks:
        compile(block, "SKILL.md", "exec")
