"""Procedural skill bodies carry compact, optional resource-directory guidance."""

import json
import logging
from pathlib import Path

import pytest

from kohakuterrarium.core.scratchpad import Scratchpad
from kohakuterrarium.skills.registry import (
    SCRATCHPAD_ENABLED_KEY,
    Skill,
    SkillRegistry,
)


@pytest.mark.parametrize(
    "body", ["", "Read references/YYY.md.\n\n", "Use ./src in the project."]
)
def test_body_without_directory_is_unchanged(body):
    skill = Skill("review", "Review", body)
    assert skill.render_body() == body


def test_directory_guidance_preserves_body_and_project_path_meaning(tmp_path):
    body = "Read references/YYY.md. Project paths are relative to the workspace.\n"
    skill = Skill("review", "Review", body, base_dir=tmp_path / "技能 with spaces")
    result = skill.render_body()
    assert result.endswith(body)
    assert result.count(str(skill.base_dir)) == 1
    assert "absolute paths" in result
    assert "explicit project-relative paths" in result


def test_two_skills_keep_their_own_directory(tmp_path):
    first = Skill("first", "First", "Read YYY.md.", base_dir=tmp_path / "one")
    second = Skill("second", "Second", "Read YYY.md.", base_dir=tmp_path / "two")
    assert str(first.base_dir) in first.render_body()
    assert str(second.base_dir) not in first.render_body()
    assert str(second.base_dir) in second.render_body()
    assert str(first.base_dir) not in second.render_body()


def test_empty_body_still_exposes_known_directory():
    skill = Skill("empty", "Empty", "", base_dir=Path.cwd())
    assert str(skill.base_dir) in skill.render_body()


def test_every_successful_toggle_is_reported_after_it_is_stored():
    seen = []
    pad = Scratchpad()
    registry = SkillRegistry(
        pad, on_toggle=lambda: seen.append(pad.get(SCRATCHPAD_ENABLED_KEY))
    )
    registry.add(Skill("one", "", ""))
    assert registry.disable("missing") is False
    assert seen == []
    registry.disable("one")
    registry.enable("one")
    assert seen == ['{"one": false}', '{"one": true}']


def _registry(**defaults: bool) -> SkillRegistry:
    registry = SkillRegistry(Scratchpad())
    for name, enabled in defaults.items():
        registry.add(Skill(name, "", "", enabled=enabled))
    return registry


def _pad(payload: str) -> Scratchpad:
    pad = Scratchpad()
    pad.set(SCRATCHPAD_ENABLED_KEY, payload)
    return pad


def test_rebinding_replays_saved_toggles_and_keeps_other_defaults():
    registry = _registry(off=True, on=False, fresh=True, fresh_off=False)
    pad = _pad('{"off": false, "on": true, "uninstalled": false}')
    assert registry.set_scratchpad(pad) is True
    states = {skill.name: skill.enabled for skill in registry.all()}
    assert states == {"off": False, "on": True, "fresh": True, "fresh_off": False}

    registry.disable("fresh")
    saved = json.loads(pad.get(SCRATCHPAD_ENABLED_KEY))
    assert saved == {"off": False, "on": True, "uninstalled": False, "fresh": False}


def test_registries_sharing_a_scratchpad_keep_each_others_toggles():
    pad = Scratchpad()
    for name in ("one", "two"):
        registry = SkillRegistry(pad)
        registry.add(Skill(name, "", ""))
        registry.disable(name)
    assert json.loads(pad.get(SCRATCHPAD_ENABLED_KEY)) == {"one": False, "two": False}


@pytest.mark.parametrize(
    "payload",
    [
        "",
        "{}",
        "{broken",
        "[true]",
        "null",
        '{"one": 0, "two": "false"}',
        "[" * 200_000,
    ],
    ids=["empty", "no-toggles", "broken", "list", "null", "not-booleans", "deep"],
)
def test_rebinding_unusable_toggles_reports_none_and_changes_nothing(payload):
    registry = _registry(one=True, two=False)
    assert registry.set_scratchpad(_pad(payload)) is False
    assert [skill.enabled for skill in registry.all()] == [True, False]


def test_non_boolean_toggles_warn_once_and_keep_defaults(caplog):
    registry = _registry(good=True, bad=True, off=False)
    logging.getLogger("kohakuterrarium").addHandler(caplog.handler)
    try:
        pad = _pad('{"good": false, "bad": "false", "off": 0}')
        assert registry.set_scratchpad(pad) is True
    finally:
        logging.getLogger("kohakuterrarium").removeHandler(caplog.handler)
    states = {skill.name: skill.enabled for skill in registry.all()}
    assert states == {"good": False, "bad": True, "off": False}
    warned = [r for r in caplog.records if "skills-enabled" in r.getMessage()]
    assert len(warned) == 1
    assert "bad" in warned[0].getMessage()
    assert "off" in warned[0].getMessage()
    assert "good" not in warned[0].getMessage()
