"""Browse and keyword-search model-discoverable skill metadata."""

import pytest

from kohakuterrarium.skills.registry import Skill, SkillRegistry
from kohakuterrarium.skills.search import (
    MAX_SKILL_ENTRY_CHARS,
    browse_skills,
    format_skill_page,
    search_skills,
)


def _registry(*skills: Skill) -> SkillRegistry:
    registry = SkillRegistry()
    registry.add_many(list(skills))
    return registry


def _names(page):
    return [skill.name for skill in page.skills]


def test_browse_shows_one_line_of_what_the_model_may_start():
    registry = _registry(
        Skill("beta", "Beta\nSecond line", "SECRET-BODY"),
        Skill("alpha", "", "", disable_model_invocation=True),
        Skill("gamma", "", "", enabled=False),
        Skill("delta", "word " * 100, ""),
    )
    head, beta, delta = format_skill_page(browse_skills(registry)).splitlines()
    assert "2 total, showing 1-2" in head
    assert beta == "- `beta` — Beta"
    assert delta.startswith("- `delta` — word word") and delta.endswith("…")
    assert len(delta) <= MAX_SKILL_ENTRY_CHARS


@pytest.mark.parametrize(
    "query, found",
    [
        ("STRASSE rollback", ["Straße-Tool"]),
        # Every word must match the same skill.
        ("deploy helper", []),
        ("keyword", []),
        ("ZEBRA", ["zebra", "alpha-zebra", "zebra-alpha"]),
        ("   ", ["Straße-Tool", "alpha-zebra", "zebra", "zebra-alpha"]),
    ],
    ids=["case and lines", "all words", "not in the body", "exact name first", "blank"],
)
def test_search_reads_names_and_whole_descriptions(query, found):
    registry = _registry(
        Skill("Straße-Tool", "Deploy services\nRollback guidance", "keyword"),
        Skill("alpha-zebra", "Unrelated helper", "rollback"),
        Skill("zebra", "", ""),
        Skill("zebra-alpha", "", ""),
    )
    assert _names(search_skills(registry, query)) == found


def test_pagination_defaults_total_and_next_page_hint():
    registry = _registry(
        *(Skill(f"topic-{i:02d}", "Topic skill", "") for i in range(15))
    )

    first = browse_skills(registry)
    assert len(first.skills) == 10
    first_text = format_skill_page(first)
    assert "15 total, showing 1-10" in first_text
    assert "Next page: skill(offset=10, limit=10)" in first_text

    second = browse_skills(registry, offset=10)
    assert _names(second) == [f"topic-{i:02d}" for i in range(10, 15)]
    second_text = format_skill_page(second)
    assert "showing 11-15" in second_text
    assert "Next page" not in second_text

    searched = format_skill_page(search_skills(registry, "topic", offset=8, limit=4))
    assert "showing 9-12" in searched
    assert 'Next page: skill(query="topic", offset=12, limit=4)' in searched


def test_limit_is_capped_at_50_and_offset_clamps_to_zero():
    registry = _registry(*(Skill(f"bulk-{i:03d}", "bulk", "") for i in range(60)))

    page = browse_skills(registry, offset=-5, limit=500)
    assert _names(page) == [f"bulk-{i:03d}" for i in range(50)]
    assert "Next page: skill(offset=50, limit=50)" in format_skill_page(page)

    past = browse_skills(registry, offset=99, limit=10)
    assert past.skills == []
    past_text = format_skill_page(past)
    assert "60 total" in past_text
    assert "past the end" in past_text


def test_nothing_to_show_is_said():
    assert format_skill_page(browse_skills(_registry())) == (
        "No skills are available (0 total)."
    )
    assert format_skill_page(search_skills(_registry(), "missing")) == (
        'No skills matching "missing" (0 total).'
    )


def test_long_query_echo_is_bounded_in_header_and_next_page_hint():
    registry = _registry(
        *(Skill(f"topic-{i:02d}", "x" * 10_000, "") for i in range(15))
    )
    query = "x" * 5_000

    text = format_skill_page(search_skills(registry, query, limit=5))
    assert "15 total, showing 1-5" in text
    assert "…" in text
    assert "x" * 300 not in text
    assert len(text) < 2_000

    next_line = next(
        line for line in text.splitlines() if line.startswith("Next page:")
    )
    assert "…" not in next_line
    assert "query=" not in next_line
    assert "same query" in next_line
    assert "offset=5" in next_line and "limit=5" in next_line

    empty = format_skill_page(search_skills(registry, "z" * 5_000))
    assert "…" in empty
    assert "z" * 300 not in empty
    assert len(empty) < 500
