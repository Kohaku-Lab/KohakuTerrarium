"""Browse and keyword-search model-discoverable skill metadata."""

from kohakuterrarium.skills.registry import Skill, SkillRegistry
from kohakuterrarium.skills.search import (
    DEFAULT_SKILL_LIST_LIMIT,
    MAX_SKILL_ENTRY_CHARS,
    MAX_SKILL_LIST_LIMIT,
    browse_skills,
    format_skill_page,
    search_skills,
)


def _registry(*skills: Skill) -> SkillRegistry:
    registry = SkillRegistry()
    registry.add_many(list(skills))
    return registry


def test_browse_lists_enabled_discoverable_skills_without_bodies():
    registry = _registry(
        Skill("beta", "Beta\nSecond line", "SECRET-BODY-BETA"),
        Skill(
            "alpha",
            "Alpha skill",
            "SECRET-BODY-ALPHA",
            disable_model_invocation=True,
        ),
        Skill("gamma", "Gamma skill", "body", enabled=False),
        Skill("delta", "Delta skill", ""),
    )

    page = browse_skills(registry)
    assert [skill.name for skill in page.skills] == ["beta", "delta"]
    assert page.total == 2
    output = format_skill_page(page)
    assert "2 total, showing 1-2" in output
    assert "- `beta` — Beta" in output
    assert "- `delta` — Delta skill" in output
    assert "Second line" not in output
    assert "SECRET-BODY" not in output
    assert "alpha" not in output
    assert "gamma" not in output


def test_search_matches_full_name_and_description_with_casefold_and_all_terms():
    registry = _registry(
        Skill(
            "Straße-Tool",
            "Deploy services\nRollback guidance",
            "plain keyword only",
        ),
        Skill("other", "Ship production changes", "deploy keyword only"),
        Skill("third", "Unrelated helper", "rollback"),
    )

    page = search_skills(registry, "STRASSE rollback")
    assert [skill.name for skill in page.skills] == ["Straße-Tool"]
    output = format_skill_page(page)
    assert "`Straße-Tool`" in output
    assert "Deploy services" in output
    assert "Rollback guidance" not in output
    assert "plain keyword" not in output

    # Every word must match the same skill; bodies are not searchable.
    assert search_skills(registry, "deploy helper").skills == []
    assert search_skills(registry, "keyword").skills == []


def test_exact_name_match_ranks_first_and_rest_stay_stable():
    registry = _registry(
        Skill("alpha-zebra", "Alpha", ""),
        Skill("zebra", "Exact", ""),
        Skill("zebra-alpha", "Tail", ""),
    )

    page = search_skills(registry, "ZEBRA")
    assert [skill.name for skill in page.skills] == [
        "zebra",
        "alpha-zebra",
        "zebra-alpha",
    ]


def test_pagination_defaults_total_and_next_page_hint():
    registry = _registry(
        *(Skill(f"topic-{i:02d}", "Topic skill", "") for i in range(15))
    )

    first = browse_skills(registry)
    assert first.limit == DEFAULT_SKILL_LIST_LIMIT == 10
    assert len(first.skills) == 10
    assert first.total == 15
    first_text = format_skill_page(first)
    assert "15 total, showing 1-10" in first_text
    assert "Next page: skill(offset=10, limit=10)" in first_text

    second = browse_skills(registry, offset=10)
    assert [skill.name for skill in second.skills] == [
        f"topic-{i:02d}" for i in range(10, 15)
    ]
    second_text = format_skill_page(second)
    assert "showing 11-15" in second_text
    assert "Next page" not in second_text

    searched = format_skill_page(search_skills(registry, "topic", offset=8, limit=4))
    assert "showing 9-12" in searched
    assert 'Next page: skill(query="topic", offset=12, limit=4)' in searched


def test_limit_is_capped_at_50_and_offset_clamps_to_zero():
    registry = _registry(*(Skill(f"bulk-{i:03d}", "bulk", "") for i in range(60)))

    page = browse_skills(registry, offset=-5, limit=500)
    assert page.offset == 0
    assert page.limit == MAX_SKILL_LIST_LIMIT == 50
    assert len(page.skills) == 50
    assert "Next page: skill(offset=50, limit=50)" in format_skill_page(page)

    past = browse_skills(registry, offset=99, limit=10)
    assert past.skills == []
    assert past.total == 60
    past_text = format_skill_page(past)
    assert "60 total" in past_text
    assert "past the end" in past_text


def test_no_matches_blank_query_and_single_line_cap():
    registry = _registry(
        Skill("long-skill", "word " * 100, ""),
        Skill("short", "short desc", ""),
    )

    assert [skill.name for skill in search_skills(registry, "word").skills] == [
        "long-skill"
    ]
    assert (
        format_skill_page(search_skills(registry, "missing"))
        == 'No skills matching "missing" (0 total).'
    )
    assert [skill.name for skill in search_skills(registry, "   ").skills] == [
        "long-skill",
        "short",
    ]

    text = format_skill_page(browse_skills(registry))
    lines = text.splitlines()
    entries = [line for line in lines if line.startswith("- ")]
    assert len(entries) == 2
    assert all(len(line) <= MAX_SKILL_ENTRY_CHARS for line in entries)
    assert entries[0].endswith("…")


def test_empty_registry_reports_zero_total():
    page = browse_skills(_registry())
    assert page.skills == []
    assert page.total == 0
    assert format_skill_page(page) == "No skills are available (0 total)."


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
