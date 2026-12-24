"""Skill index eligibility and overflow guidance."""

from kohakuterrarium.skills.index import build_skill_index
from kohakuterrarium.skills.registry import Skill, SkillRegistry


def test_index_leaves_out_what_the_model_may_not_start_and_points_to_the_rest():
    registry = SkillRegistry()
    for i in range(8):
        registry.add(Skill(f"visible-{i}", "x" * 80, ""))
    registry.add(Skill("hidden", "", "", disable_model_invocation=True))
    registry.add(Skill("disabled", "", "", enabled=False))
    index = build_skill_index(registry, budget_bytes=700)
    assert "visible-0" in index and "omitted" in index
    assert "hidden" not in index and "disabled" not in index
    assert "`skill()`" in index and '`skill(query="...")`' in index


def test_budget_counts_utf8_bytes():
    registry = SkillRegistry()
    for i in range(2):
        registry.add(Skill(f"demo-{i}", "\u754c" * 150, ""))
    index = build_skill_index(registry, budget_bytes=600)
    assert "demo-0" in index and "demo-1" not in index
    assert "1 more skill(s) omitted" in index
    assert "omitted" not in build_skill_index(registry, budget_bytes=1200)
