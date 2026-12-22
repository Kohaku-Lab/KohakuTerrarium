"""Skill index eligibility and overflow guidance."""

from types import SimpleNamespace

from kohakuterrarium.skills.index import build_skill_index
from kohakuterrarium.skills.registry import Skill, SkillRegistry


def test_index_excludes_hidden_and_disabled_and_overflow_points_to_discovery():
    registry = SkillRegistry()
    for i in range(8):
        registry.add(Skill(f"visible-{i}", "x" * 80, ""))
    registry.add(Skill("hidden", "hidden", "", disable_model_invocation=True))
    registry.add(Skill("disabled", "disabled", "", enabled=False))

    index = build_skill_index(registry, budget_bytes=700)

    assert "visible-0" in index
    assert "hidden" not in index
    assert "disabled" not in index
    assert "omitted" in index
    assert "`skill()`" in index
    assert '`skill(query="...")`' in index
    assert "the `skill` tool directly" not in index


def test_index_accepts_duck_typed_registry_from_the_overflow_report():
    class Registry(list):
        def list_enabled(self):
            return self

    registry = Registry(
        SimpleNamespace(
            name=f"demo-{i:03d}",
            description="x" * 150,
            invocation_blocked=False,
        )
        for i in range(100)
    )

    index = build_skill_index(registry, budget_bytes=512)

    assert "omitted" in index
    assert "`skill()`" in index
    assert "skill(query=" in index


def test_budget_counts_utf8_bytes():
    registry = SkillRegistry()
    for i in range(2):
        registry.add(Skill(f"demo-{i}", "\u754c" * 150, ""))
    index = build_skill_index(registry, budget_bytes=600)
    assert "demo-0" in index and "demo-1" not in index
    assert "1 more skill(s) omitted" in index
    assert "omitted" not in build_skill_index(registry, budget_bytes=1200)
