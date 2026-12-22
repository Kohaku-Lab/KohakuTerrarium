"""Build a deterministic, byte-bounded index of model-invocable skills."""

from kohakuterrarium.skills.registry import Skill, SkillRegistry

DEFAULT_SKILL_INDEX_BUDGET_BYTES = 4096


def model_discoverable_skills(registry: SkillRegistry | None) -> list[Skill]:
    """Return enabled model-discoverable skills sorted by name."""
    if registry is None:
        return []
    eligible = [s for s in registry.list_enabled() if not s.invocation_blocked]
    eligible.sort(key=lambda s: s.name)
    return eligible


def build_skill_index(
    registry: SkillRegistry | None,
    *,
    budget_bytes: int = DEFAULT_SKILL_INDEX_BUDGET_BYTES,
) -> str:
    """List enabled model-invocable skills within the configured byte budget."""
    if registry is None or len(registry) == 0:
        return ""
    eligible = model_discoverable_skills(registry)
    if not eligible:
        return ""

    header = "## Skills\n\n"
    preamble = (
        "Call `skill` directly (`name`, optional `arguments`) and follow the "
        "returned instructions. It loads the full body; do not call `info` first.\n\n"
    )

    lines: list[str] = [header, preamble]
    used = _size(header) + _size(preamble)
    omitted = 0
    for skill in eligible:
        line = _format_entry(skill)
        # A non-empty registry must expose at least one discoverable skill.
        size = _size(line)
        if used + size > budget_bytes and len(lines) > 2:
            omitted += 1
            continue
        lines.append(line)
        used += size
    if omitted:
        overflow = (
            f"\n*({omitted} more skill(s) omitted to stay within the "
            f"{budget_bytes}-byte skill-index budget; call `skill()` to browse "
            'or `skill(query="...")` to search.)*\n'
        )
        lines.append(overflow)
    return "".join(lines).rstrip() + "\n"


def _size(text: str) -> int:
    return len(text.encode("utf-8", "surrogatepass"))


def _format_entry(skill: Skill) -> str:
    lines = (skill.description or "").splitlines()
    desc = lines[0].strip() if lines else ""
    suffix = f" — {desc}" if desc else ""
    return f"- `{skill.name}`{suffix}\n"
