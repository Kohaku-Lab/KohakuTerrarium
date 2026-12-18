"""Browse and keyword-search discoverable skills without loading bodies."""

import json
from dataclasses import dataclass

from kohakuterrarium.skills.index import model_discoverable_skills
from kohakuterrarium.skills.registry import Skill, SkillRegistry

DEFAULT_SKILL_LIST_LIMIT = 10
MAX_SKILL_LIST_LIMIT = 50
MAX_SKILL_ENTRY_CHARS = 200
MAX_SKILL_QUERY_DISPLAY_CHARS = 100


@dataclass(frozen=True)
class SkillPage:
    """One page of skill results with the pagination metadata for next steps."""

    skills: list[Skill]
    total: int
    offset: int
    limit: int
    query: str = ""

    @property
    def next_offset(self) -> int:
        return self.offset + len(self.skills)


def browse_skills(
    registry: SkillRegistry | None,
    *,
    offset: int = 0,
    limit: int = DEFAULT_SKILL_LIST_LIMIT,
) -> SkillPage:
    """Return one alphabetical page of model-discoverable skills."""
    offset, limit = clamp_page_bounds(offset, limit)
    return _page(model_discoverable_skills(registry), offset, limit)


def search_skills(
    registry: SkillRegistry | None,
    query: str = "",
    *,
    offset: int = 0,
    limit: int = DEFAULT_SKILL_LIST_LIMIT,
) -> SkillPage:
    """Search discoverable names and descriptions with AND-ed casefold terms."""
    query = (query or "").strip()
    if not query:
        return browse_skills(registry, offset=offset, limit=limit)
    offset, limit = clamp_page_bounds(offset, limit)
    terms = query.casefold().split()
    matched = [
        skill
        for skill in model_discoverable_skills(registry)
        if all(term in _search_text(skill) for term in terms)
    ]
    exact = query.casefold()
    matched.sort(key=lambda skill: 0 if skill.name.casefold() == exact else 1)
    return _page(matched, offset, limit, query=query)


def format_skill_page(page: SkillPage) -> str:
    """Render one skill page with one-line entries, total, and next page."""
    display_query = _display_query(page.query)
    label = f" matching {display_query}" if page.query else ""
    if page.total == 0:
        if page.query:
            return f"No skills matching {display_query} (0 total)."
        return "No skills are available (0 total)."
    lines: list[str] = []
    if page.skills:
        first = page.offset + 1
        last = page.offset + len(page.skills)
        lines.append(f"Skills{label} ({page.total} total, showing {first}-{last}):")
        lines.extend(format_skill_entry(skill) for skill in page.skills)
    else:
        lines.append(
            f"Skills{label} ({page.total} total, offset {page.offset} is past the end)."
        )
    if page.skills and page.next_offset < page.total:
        lines.append(_next_page_hint(page))
    return "\n".join(lines)


def format_skill_entry(skill: Skill) -> str:
    """Render one line, keeping the complete name and capping only the description."""
    name = _one_line(skill.name)
    description = _one_line(skill.description)
    prefix = f"- `{name}`"
    if not description:
        return prefix
    budget = MAX_SKILL_ENTRY_CHARS - len(prefix) - len(" — ")
    if budget <= 0:
        return prefix
    if len(description) > budget:
        description = description[: budget - 1] + "…" if budget > 1 else "…"
    return f"{prefix} — {description}"


def clamp_page_bounds(offset: int, limit: int) -> tuple[int, int]:
    """Clamp pagination bounds to a nonnegative offset and 1..max limit."""
    return max(0, int(offset)), max(1, min(int(limit), MAX_SKILL_LIST_LIMIT))


def _page(
    skills: list[Skill],
    offset: int,
    limit: int,
    *,
    query: str = "",
) -> SkillPage:
    return SkillPage(
        skills=skills[offset : offset + limit],
        total=len(skills),
        offset=offset,
        limit=limit,
        query=query,
    )


def _search_text(skill: Skill) -> str:
    return f"{skill.name}\n{skill.description or ''}".casefold()


def _one_line(text: str) -> str:
    for line in (text or "").splitlines():
        collapsed = " ".join(line.split())
        if collapsed:
            return collapsed
    return ""


def _quote(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _normalize_query(query: str) -> str:
    return " ".join((query or "").split())


def _display_query(query: str) -> str:
    text = _normalize_query(query)
    if len(text) > MAX_SKILL_QUERY_DISPLAY_CHARS:
        text = text[: MAX_SKILL_QUERY_DISPLAY_CHARS - 1] + "…"
    return _quote(text)


def _next_page_hint(page: SkillPage) -> str:
    args: list[str] = []
    if page.query:
        normalized = _normalize_query(page.query)
        if len(normalized) > MAX_SKILL_QUERY_DISPLAY_CHARS:
            return (
                "Next page: call skill with the same query as above, "
                f"offset={page.next_offset}, limit={page.limit}"
            )
        args.append(f"query={_quote(normalized)}")
    args.append(f"offset={page.next_offset}")
    args.append(f"limit={page.limit}")
    return f"Next page: skill({', '.join(args)})"
