"""Resume reconciliation of generated skill indexes."""

from kohakuterrarium.skills.index import build_skill_index, sync_skill_index
from kohakuterrarium.skills.registry import Skill, SkillRegistry


def test_index_replacement_preserves_other_sections_and_budget():
    registry = SkillRegistry()
    for name in ("alpha", "beta"):
        registry.add(Skill(name=name, description="example", body="body", enabled=True))
    full = build_skill_index(registry)
    short = build_skill_index(registry, budget_bytes=1)
    prefix = "## Skills\n\nMy own instructions.\n\n"
    suffix = "\n\n## More\n\nKeep me."
    assert "omitted" in short
    assert sync_skill_index(prefix + short + suffix, full) == prefix + full + suffix
    assert sync_skill_index(prefix + full + suffix, short) == prefix + short + suffix
    assert sync_skill_index(prefix, "") == prefix
    generated = "Example.\n\n" + full
    assert sync_skill_index("Legacy replacement.", generated) == "Legacy replacement."
    assert (
        sync_skill_index("Old directory.", generated, generated_base=True)
        == "Old directory.\n\n" + full
    )
    assert sync_skill_index(generated, "Example.") == "Example."
    assert sync_skill_index("Example.", generated) == generated
    first = full + "\n\nExample."
    assert sync_skill_index(first, "Example.") == "Example."
    assert sync_skill_index("Example.", first) == generated


def test_previous_info_based_index_is_removed():
    old = (
        "## Skills\n\nProcedural skills loaded for this session. Invoke explicitly with "
        "the `skill` tool (`name`, optional `arguments`) or read full docs "
        "via the `info` tool.\n\n- `hidden` — obsolete\n\n"
        "Run `info` for the full body before executing a skill.\n"
    )
    assert sync_skill_index(old, "") == ""
